using System;
using System.Net;
using System.Reflection;
using System.Threading.Tasks;
using NLog;
using NLog.Config;
using NLog.Targets;
using NUnit.Framework;
using NzbDrone.Common.Cache;
using NzbDrone.Common.Http;
using NzbDrone.Common.Http.Dispatchers;
using NzbDrone.Core.Configuration;
using NzbDrone.Core.MetadataSource.Hardcover;

namespace Chaptarr.Core.Test.MetadataSource
{
    [TestFixture]
    public class HardcoverDescriptionHttpTraceFixture
    {
        private const string BodyMarker = "synthetic-sensitive-error-body";

        public class Proxy : DispatchProxy
        {
            public Func<MethodInfo, object[], object> Handler { get; set; }
            protected override object Invoke(MethodInfo method, object[] args) => Handler(method, args);
        }

        private static T Stub<T>(Func<MethodInfo, object[], object> handler) where T : class
        {
            var stub = DispatchProxy.Create<T, Proxy>();
            ((Proxy)(object)stub).Handler = handler;
            return stub;
        }

        [TestCase(false, false, HttpStatusCode.Unauthorized)]
        [TestCase(false, true, HttpStatusCode.InternalServerError)]
        [TestCase(false, true, HttpStatusCode.OK)]
        [TestCase(true, false, HttpStatusCode.Unauthorized)]
        [TestCase(true, true, HttpStatusCode.InternalServerError)]
        [TestCase(true, true, HttpStatusCode.OK)]
        public void response_body_suppression_is_opt_in_and_survives_redirects(bool suppress, bool logContent, HttpStatusCode finalStatus)
        {
            using var factory = new LogFactory();
            var target = new MemoryTarget { Layout = "${level}|${message}|${exception:format=tostring}" };
            var logging = new LoggingConfiguration();
            logging.AddRule(LogLevel.Trace, LogLevel.Fatal, target);
            factory.Configuration = logging;
            var calls = 0;
            var dispatcher = Stub<IHttpDispatcher>((_, args) =>
            {
                calls++;
                var outgoing = (HttpRequest)args[0];
                var headers = new HttpHeader { { "Content-Type", "application/json" }, { "Location", "/redirected" } };
                return Task.FromResult(new HttpResponse(outgoing, headers, BodyMarker,
                    calls == 1 ? HttpStatusCode.TemporaryRedirect : finalStatus));
            });
            var http = new HttpClient(Array.Empty<IHttpRequestInterceptor>(), new CacheManager(), null, dispatcher, factory.GetLogger("redirect-http-trace"));
            var request = new HttpRequest("https://example.invalid/start")
            {
                AllowAutoRedirect = true,
                LogResponseContent = logContent
            };
            Assert.That(request.SuppressResponseContent, Is.False, "unrelated requests retain the existing default");
            request.SuppressResponseContent = suppress;
            if ((int)finalStatus >= 400)
            {
                var error = Assert.Throws<HttpException>(() => http.Execute(request));
                Assert.That(error.Response.Content, Is.EqualTo(BodyMarker), "logging suppression must not discard the response");
            }
            else
            {
                Assert.That(http.Execute(request).Content, Is.EqualTo(BodyMarker));
            }

            factory.Flush();
            Assert.That(calls, Is.EqualTo(2));
            var trace = string.Join("\n", target.Logs);
            Assert.That(trace, Does.Contain(": 307."));
            Assert.That(trace, Does.Contain("Redirected to"));
            if (suppress) Assert.That(trace, Does.Not.Contain(BodyMarker));
            else Assert.That(trace, Does.Contain(BodyMarker));
        }

        [TestCase(HttpStatusCode.Unauthorized)]
        [TestCase(HttpStatusCode.Forbidden)]
        [TestCase(HttpStatusCode.TooManyRequests)]
        [TestCase(HttpStatusCode.InternalServerError)]
        [TestCase(HttpStatusCode.Found)]
        [TestCase(HttpStatusCode.SeeOther)]
        [TestCase(HttpStatusCode.TemporaryRedirect)]
        [TestCase(HttpStatusCode.PermanentRedirect)]
        public void optional_description_does_not_log_response_body_through_real_http_client(HttpStatusCode status)
        {
            using var factory = new LogFactory();
            var target = new MemoryTarget { Layout = "${level}|${message}|${exception:format=tostring}" };
            var logging = new LoggingConfiguration();
            logging.AddRule(LogLevel.Trace, LogLevel.Fatal, target);
            factory.Configuration = logging;
            var calls = 0;
            var dispatcher = Stub<IHttpDispatcher>((method, args) =>
            {
                Assert.That(method.Name, Is.EqualTo("GetResponseAsync"));
                calls++;
                var request = (HttpRequest)args[0];
                Assert.That(request.Headers["Authorization"], Is.EqualTo("Bearer synthetic-test-token"));
                var headers = new HttpHeader { { "Content-Type", "application/json" }, { "Location", "https://example.invalid/redirect" } };
                return Task.FromResult(new HttpResponse(request, headers, "{\"error\":\"" + BodyMarker + "\"}", status));
            });
            var http = new HttpClient(Array.Empty<IHttpRequestInterceptor>(), new CacheManager(), null, dispatcher, factory.GetLogger("real-http-trace"));
            var config = Stub<IConfigService>((method, _) => method.Name switch
            {
                "get_HardcoverEnabled" => true,
                "get_HardcoverApiToken" => "synthetic-test-token",
                _ => throw new AssertionException(method.Name)
            });

            Assert.That(new HardcoverSearchClient(http, config).GetDescription("hc:463439"), Is.Null);
            factory.Flush();
            Assert.That(calls, Is.EqualTo(1), "optional lookup must not follow redirects or retry");
            var trace = string.Join("\n", target.Logs);
            Assert.That(trace, Does.Contain("Res: HTTP/"), "prove the real Trace response sink was exercised");
            Assert.That(trace, Does.Not.Contain(BodyMarker));
            Assert.That(trace, Does.Not.Contain("synthetic-test-token"));
        }
    }
}
