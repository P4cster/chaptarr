using System;
using System.Linq;
using System.Net;
using System.Reflection;
using System.Text;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;
using NUnit.Framework;
using NzbDrone.Common.Http;
using NzbDrone.Core.Configuration;
using NzbDrone.Core.MetadataSource.Hardcover;

namespace Chaptarr.Core.Test.MetadataSource
{
    public partial class HardcoverSearchClientFixture
    {
        private static HttpResponse DescriptionResponse(HttpRequest request)
        {
            using var payload = JsonDocument.Parse(Encoding.UTF8.GetString(request.ContentData));
            var id = payload.RootElement.GetProperty("variables").GetProperty("id").GetInt32();
            return JsonResponse(request, JsonSerializer.Serialize(new { data = new { books = new[] { new { id, description = "Description" } } } }));
        }

        [TestCase(null)]
        [TestCase("")]
        [TestCase("463439")]
        [TestCase(" hc:463439")]
        [TestCase("hc:463439\n")]
        [TestCase("hc:hc:463439")]
        [TestCase("HC:463439")]
        [TestCase("hc:0")]
        [TestCase("hc:-1")]
        [TestCase("hc:01")]
        [TestCase("hc:2147483648")]
        [TestCase("hc:edition:463439")]
        [TestCase("gr:463439")]
        public void description_rejects_invalid_identity_without_http(string id)
        {
            var http = new RecordingHttpClient(DescriptionResponse);
            Assert.That(CreateClient(http).GetDescription(id), Is.Null);
            Assert.That(http.Requests, Is.Empty);
        }

        [TestCase("{}")]
        [TestCase("not JSON")]
        [TestCase("{\"data\":null}")]
        [TestCase("{\"data\":{\"books\":[]}}")]
        [TestCase("{\"data\":{\"books\":[{\"id\":1,\"description\":\"Wrong book\"}]}}")]
        [TestCase("{\"data\":{\"books\":[{\"id\":463439,\"description\":null}]}}")]
        [TestCase("{\"data\":{\"books\":[{\"id\":463439,\"description\":\"  \"}]}}")]
        [TestCase("{\"data\":{\"books\":[{\"id\":463439,\"description\":7}]}}")]
        [TestCase("{\"errors\":[{\"message\":\"failure\"}],\"data\":{\"books\":[{\"id\":463439,\"description\":\"Partial\"}]}}")]
        public void description_invalid_or_empty_response_is_nonfatal_and_negative_cached(string response)
        {
            var http = new RecordingHttpClient(request => JsonResponse(request, response));
            var client = CreateClient(http);
            Assert.That(client.GetDescription("hc:463439"), Is.Null);
            Assert.That(client.GetDescription("hc:463439"), Is.Null);
            Assert.That(http.Requests, Has.Count.EqualTo(1));
        }

        [TestCase(HttpStatusCode.Unauthorized)]
        [TestCase(HttpStatusCode.Forbidden)]
        [TestCase(HttpStatusCode.InternalServerError)]
        [TestCase(HttpStatusCode.TooManyRequests)]
        public void description_http_failures_do_not_retry_and_cool_down_other_ids(HttpStatusCode status)
        {
            var now = DateTime.UtcNow;
            var http = new RecordingHttpClient(request => throw new HttpException(request, JsonResponse(request, "{}", status)));
            var client = CreateClient(http);
            client.DescriptionClock = () => now;
            Assert.That(client.GetDescription("hc:463439"), Is.Null);
            Assert.That(client.GetDescription("hc:463440"), Is.Null);
            Assert.That(http.Requests, Has.Count.EqualTo(1));
            now = now.AddSeconds(61);
            client.GetDescription("hc:463440");
            Assert.That(http.Requests, Has.Count.EqualTo(2));
        }

        [TestCase("120", 120)]
        [TestCase("garbage", 60)]
        [TestCase("99999", 3600)]
        public void description_rate_limit_honors_bounded_retry_after(string retryAfter, int seconds)
        {
            var now = DateTime.UtcNow;
            var http = new RecordingHttpClient(request => new HttpResponse(request,
                new HttpHeader { { "Retry-After", retryAfter } }, "{}", HttpStatusCode.TooManyRequests));
            var client = CreateClient(http);
            client.DescriptionClock = () => now;
            client.GetDescription("hc:1");
            now = now.AddSeconds(seconds - 1);
            client.GetDescription("hc:2");
            Assert.That(http.Requests, Has.Count.EqualTo(1));
            now = now.AddSeconds(2);
            client.GetDescription("hc:2");
            Assert.That(http.Requests, Has.Count.EqualTo(2));
        }

        [Test]
        public void description_timeout_is_nonfatal_and_negative_cache_expires()
        {
            var now = DateTime.UtcNow;
            var http = new RecordingHttpClient(_ => throw new TimeoutException());
            var client = CreateClient(http);
            client.DescriptionClock = () => now;
            client.GetDescription("hc:1");
            now = now.AddMinutes(2);
            client.GetDescription("hc:1");
            Assert.That(http.Requests, Has.Count.EqualTo(1));
            now = now.AddMinutes(4);
            client.GetDescription("hc:1");
            Assert.That(http.Requests, Has.Count.EqualTo(2));
        }

        [Test]
        public void description_cache_is_bounded_and_success_expires()
        {
            var now = DateTime.UtcNow;
            var http = new RecordingHttpClient(DescriptionResponse);
            var client = CreateClient(http);
            client.DescriptionClock = () => now;
            for (var id = 1; id <= 257; id++) client.GetDescription($"hc:{id}");
            client.GetDescription("hc:1");
            Assert.That(http.Requests, Has.Count.EqualTo(258), "oldest entry must be evicted");
            now = now.AddHours(7);
            client.GetDescription("hc:1");
            Assert.That(http.Requests, Has.Count.EqualTo(259));
        }

        [Test]
        public void description_configuration_gates_cached_values_and_token_changes_clear_cache()
        {
            var config = DispatchProxy.Create<IConfigService, ConfigServiceProxy>();
            var settings = (ConfigServiceProxy)config;
            var http = new RecordingHttpClient(DescriptionResponse);
            var client = new HardcoverSearchClient(http, config);
            Assert.That(client.GetDescription("hc:1"), Is.EqualTo("Description"));
            settings.Enabled = false;
            Assert.That(client.GetDescription("hc:1"), Is.Null);
            settings.Enabled = true;
            settings.Token = " ";
            Assert.That(client.GetDescription("hc:1"), Is.Null);
            settings.Token = "different-test-token";
            Assert.That(client.GetDescription("hc:1"), Is.EqualTo("Description"));
            Assert.That(http.Requests, Has.Count.EqualTo(2));
            Assert.That(http.Requests.Last().Headers["Authorization"], Is.EqualTo("Bearer different-test-token"));
        }

        [Test]
        public async Task description_concurrent_requests_are_coalesced()
        {
            using var entered = new ManualResetEventSlim();
            using var release = new ManualResetEventSlim();
            var http = new RecordingHttpClient(request =>
            {
                entered.Set();
                if (!release.Wait(TimeSpan.FromSeconds(5))) throw new TimeoutException();
                return DescriptionResponse(request);
            });
            var client = CreateClient(http);
            var first = Task.Run(() => client.GetDescription("hc:1"));
            Assert.That(entered.Wait(TimeSpan.FromSeconds(5)), Is.True);
            var second = Task.Run(() => client.GetDescription("hc:1"));
            release.Set();
            Assert.That(await first, Is.EqualTo("Description"));
            Assert.That(await second, Is.EqualTo("Description"));
            Assert.That(http.Requests, Has.Count.EqualTo(1));
        }
    }
}
