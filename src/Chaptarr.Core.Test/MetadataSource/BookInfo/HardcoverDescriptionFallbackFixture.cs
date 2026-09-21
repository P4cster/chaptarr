using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Net;
using System.Reflection;
using Chaptarr.Api.V1.Books;
using Newtonsoft.Json.Linq;
using NLog;
using NUnit.Framework;
using NzbDrone.Common.Cache;
using NzbDrone.Common.Http;
using NzbDrone.Core.Books;
using NzbDrone.Core.Configuration;
using NzbDrone.Core.MetadataSource;
using NzbDrone.Core.MetadataSource.BookInfo;
using NzbDrone.Core.MetadataSource.Hardcover;

namespace Chaptarr.Core.Test.MetadataSource.BookInfo
{
    [TestFixture]
    public class HardcoverDescriptionFallbackFixture
    {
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

        private static JObject Fixture() => JObject.Parse(File.ReadAllText(Path.Combine(TestContext.CurrentContext.TestDirectory, "Fixtures", "description-work.json")));

        private static (BookInfoProxy Proxy, Func<int> Calls) Create(JObject fixture, bool fail = false, bool enabled = true)
        {
            var calls = 0;
            var config = Stub<IConfigService>((m, _) => m.Name switch
            {
                "get_MetadataServerUrl" => "http://metadata.invalid",
                "get_HardcoverEnabled" => enabled,
                "get_HardcoverApiToken" => "test-token",
                _ => throw new NotImplementedException(m.Name)
            });
            var http = Stub<IHttpClient>((m, args) =>
            {
                var request = (HttpRequest)args[0];
                if (request.Url.ToString().Contains("api.hardcover.app"))
                {
                    calls++;
                    if (fail) throw new TimeoutException();
                    return new HttpResponse(request, new HttpHeader(), "{\"data\":{\"books\":[{\"id\":463439,\"description\":\"English work description\"}]}}", HttpStatusCode.OK);
                }

                return new HttpResponse(request, new HttpHeader(), fixture.ToString(), HttpStatusCode.OK);
            });
            var logger = LogManager.GetCurrentClassLogger();
            return (new BookInfoProxy(http, null, null, new HardcoverSearchClient(http, config), null, null, null, null,
                config, new MetadataRequestBuilder(config), logger, new CacheManager(),
                new MetadataServerHealthGate(config, new MetadataServerHealthService(logger), logger)), () => calls);
        }

        private static IEnumerable<TestCaseData> RawIdentityCases()
        {
            var sources = new[] { "id", "hardcoverBookId", "hardcoverWorkId", "providerIds:list", "providerIds:scalar", "providerIdsAll", "provider_ids_all", "provider_ids" };
            var values = new[] { null, "", " ", " hc:463439 ", "hc:463439\n", "hc:hc:463439", "HC:463439", "463439", "hc:0", "hc:-1", "hc:0463439", "hc:2147483648", "hc:edition:463439", "gr:463439", "hc:463439" };
            foreach (var legacyEnvelope in new[] { false, true })
            foreach (var source in sources)
            foreach (var key in source.StartsWith("provider") ? new[] { "hc", "hardcover" } : new[] { "direct" })
            foreach (var value in values)
            {
                yield return new TestCaseData(source, key, value, legacyEnvelope);
            }
        }

        private static JObject WithRawIdentity(string source, string key, string value, bool legacyEnvelope)
        {
            var fixture = Fixture();
            var work = (JObject)fixture["work"];
            foreach (var field in new[] { "hardcoverBookId", "hardcoverWorkId", "providerIds", "providerIdsAll", "provider_ids_all", "provider_ids" }) work.Remove(field);
            work["id"] = "gr:48382891";
            work["goodreadsWorkId"] = "gr:48382891";
            if (source.StartsWith("provider"))
            {
                var map = source.Split(':')[0];
                var list = source.EndsWith(":list") || source == "providerIdsAll" || source == "provider_ids_all";
                work[map] = new JObject { [key] = list ? new JArray(value) : (JToken)new JValue(value) };
            }
            else
            {
                work[source] = value;
            }

            if (legacyEnvelope)
            {
                fixture["editions"] = work["editions"].DeepClone();
                work.Remove("editions");
            }

            return fixture;
        }

        [TestCaseSource(nameof(RawIdentityCases))]
        public void public_work_lookup_validates_raw_identity_before_any_normalization(string source, string key, string value, bool legacyEnvelope)
        {
            var (proxy, calls) = Create(WithRawIdentity(source, key, value, legacyEnvelope));
            var valid = value == "hc:463439";
            Book book;
            try
            {
                book = proxy.GetWorkInfo("gr:48382891", BookMediaType.Audiobook, "gr:4192148").Item2;
            }
            catch (InvalidOperationException ex) when (!valid && ex.Message.StartsWith("Provider ID '"))
            {
                // General matching already rejects some malformed identities. This slice must
                // not relax that policy; assert that enrichment did not make an HTTP call.
                Assert.That(calls(), Is.Zero);
                return;
            }

            Assert.That(calls(), Is.EqualTo(valid ? 1 : 0), "invalid source IDs must not be repaired into a provider request");
            if (valid) Assert.That(book.Overview, Is.EqualTo("English work description"));
            else Assert.That(book.Overview, Is.Null.Or.Empty);
            Assert.That(book.Editions, Is.Not.Empty, "general metadata conversion remains available");
        }

        [Test]
        public void ignored_legacy_alias_does_not_break_usable_metadata(
            [Values("{\"unexpected\":\"value\"}", "[\"nested\"]", "463439", "true", "\" hc:463439 \"", "\"hc:463439\"")] string rawJson,
            [Values] bool enabled, [Values] bool existing)
        {
            var fixture = WithRawIdentity("providerIds:list", "hc", null, false);
            var work = fixture["work"];
            work["providerIdsAll"] = new JObject { ["gr"] = new JArray("gr:48382891") };
            // Keep the malformed token nested: JArray's enumerable constructor can flatten arrays.
            work["providerIds"] = new JObject { ["hc"] = new JArray { JToken.Parse(rawJson) } };
            work["description"] = existing ? "Deutsche Werkbeschreibung" : null;
            var (proxy, calls) = Create(fixture, enabled: enabled);
            var book = proxy.GetWorkInfo("gr:48382891", BookMediaType.Audiobook, "gr:4192148").Item2;
            var enrich = enabled && !existing && rawJson == "\"hc:463439\"";

            Assert.That(calls(), Is.EqualTo(enrich ? 1 : 0));
            Assert.That(book.Overview, Is.EqualTo(existing ? "Deutsche Werkbeschreibung" : enrich ? "English work description" : null));
            Assert.That(book.Editions, Is.Not.Empty);
            Assert.That(book.GoodreadsWorkId, Is.EqualTo("gr:48382891"));
            Assert.That(book.HardcoverBookId, Is.Null.Or.Empty, "general matching must still ignore the legacy map");
        }

        [TestCase("{\"unexpected\":\"value\"}")]
        [TestCase("[\"hc:463439\"]")]
        [TestCase("463439")]
        [TestCase("true")]
        public void invalid_first_non_null_legacy_alias_is_not_skipped_for_a_valid_token(string rawJson)
        {
            var fixture = WithRawIdentity("providerIds:list", "hc", null, false);
            fixture["work"]["providerIdsAll"] = new JObject { ["gr"] = new JArray("gr:48382891") };
            fixture["work"]["providerIds"] = new JObject
            {
                ["hc"] = new JArray { JValue.CreateNull(), JToken.Parse(rawJson), new JValue("hc:463439") },
                ["hardcover"] = "hc:463439"
            };
            var (proxy, calls) = Create(fixture);
            var book = proxy.GetWorkInfo("gr:48382891").Item2;
            Assert.That(calls(), Is.Zero);
            Assert.That(book.Overview, Is.Null.Or.Empty);
            Assert.That(book.Editions, Is.Not.Empty);
        }

        [Test]
        public void invalid_preferred_alias_is_not_replaced_with_a_later_valid_alias_for_description()
        {
            var fixture = WithRawIdentity("providerIdsAll", "hc", " hc:463439 ", false);
            fixture["work"]["providerIdsAll"]["hc"] = new JArray(" hc:463439 ", "hc:463439");
            var (proxy, calls) = Create(fixture);
            var book = proxy.GetWorkInfo("gr:48382891").Item2;
            Assert.That(calls(), Is.Zero);
            Assert.That(book.HardcoverBookId, Is.EqualTo("hc:463439"), "existing matching normalization is intentionally unchanged");
        }

        [Test]
        public void captured_work_gets_fallback_without_changing_german_edition_and_reuses_lookup()
        {
            var (proxy, calls) = Create(Fixture());
            var book = proxy.GetWorkInfo("gr:48382891", BookMediaType.Audiobook, "gr:4192148").Item2;
            Assert.That(book.Overview, Is.EqualTo("English work description"));
            Assert.That(book.HardcoverBookId, Is.EqualTo("hc:463439"));
            Assert.That(book.Editions.All(e => string.IsNullOrWhiteSpace(e.Overview)), Is.True);
            var selected = book.Editions.Single(e => e.ForeignEditionId == "gr:229993331-audiobook");
            Assert.That(selected.Title, Is.EqualTo("Synthetisches Testbuch"));
            selected.Monitored = true;
            Assert.That(book.ToResource().Overview, Is.EqualTo(book.Overview));
            selected.Overview = "Deutsche Beschreibung";
            Assert.That(book.ToResource().Overview, Is.EqualTo(selected.Overview));
            proxy.GetWorkInfo("hc:463439", BookMediaType.Audiobook, "hc:85052");
            Assert.That(calls(), Is.EqualTo(1));
        }

        [TestCase(true)]
        [TestCase(false)]
        public void existing_remote_text_suppresses_fallback(bool workText)
        {
            var fixture = Fixture();
            if (workText) fixture["work"]["description"] = "Deutscher Text";
            else fixture["work"]["editions"][0]["description"] = "Deutscher Editionstext";
            var (proxy, calls) = Create(fixture);
            proxy.GetWorkInfo("hc:463439");
            Assert.That(calls(), Is.Zero);
        }

        [TestCase("Deutsche Werkbeschreibung")]
        [TestCase("Existing English description")]
        public void fallback_refresh_preserves_existing_work_description(string existing)
        {
            var (proxy, _) = Create(Fixture());
            var remote = proxy.GetWorkInfo("hc:463439").Item2;
            var local = RefreshEntityCopy.CloneBook(remote, includeEditions: true);
            local.Id = 42;
            local.Overview = existing;
            var service = new RefreshBookService(null, null, null, null, null, null, null, null, null, null, null, null, null, null, LogManager.GetCurrentClassLogger());
            var update = typeof(RefreshBookService).GetMethod("UpdateEntity", BindingFlags.NonPublic | BindingFlags.Instance);
            update.Invoke(service, new object[] { local, remote });
            Assert.That(local.Overview, Is.EqualTo(existing));
            Assert.That(update.Invoke(service, new object[] { local, remote }).ToString(), Is.EqualTo("None"));
            Assert.That(remote.Overview, Is.EqualTo("English work description"));
        }

        [TestCase(null)]
        [TestCase("Deutsche Beschreibung")]
        public void full_refresh_preserves_selected_edition_and_file_links_and_is_repeatable(string editionText)
        {
            var (proxy, _) = Create(Fixture());
            var remote = proxy.GetWorkInfo("hc:463439").Item2;
            remote.Author = null;
            remote.AuthorId = 0;
            remote.Editions = remote.Editions.Where(e => e.ForeignEditionId == "gr:229993331-audiobook").ToList();
            var local = RefreshEntityCopy.CloneBook(remote, includeEditions: true);
            local.Id = 42;
            local.Overview = null;
            local.AnyEditionOk = false;
            local.AudiobookMonitored = true;
            var edition = local.Editions.Single();
            edition.Id = 20;
            edition.BookId = local.Id;
            edition.Book = local;
            edition.Monitored = true;
            edition.ManualAdd = true;
            edition.Overview = editionText;
            var file = new NzbDrone.Core.MediaFiles.BookFile { Id = 9, EditionId = 20, Path = "/not-mounted/book.m4b" };
            edition.BookFiles = new List<NzbDrone.Core.MediaFiles.BookFile> { file };
            local.BookFiles = edition.BookFiles;
            var before = Newtonsoft.Json.JsonConvert.SerializeObject(new { edition.Title, edition.Language, edition.NarratorNames, edition.Monitored, edition.ManualAdd, file.EditionId, file.Path, file.Quality });
            var writes = 0;
            var books = Stub<IBookService>((m, _) => m.Name switch
            {
                "UpdateMany" => null,
                "GetBook" => local,
                _ => throw new AssertionException(m.Name)
            });
            var editions = Stub<IEditionService>((m, args) =>
            {
                if (m.Name == "UpdateMany") { writes += ((List<Edition>)args[0]).Count; return null; }
                throw new AssertionException(m.Name);
            });
            var tags = Stub<NzbDrone.Core.MediaFiles.IMetadataTagService>((m, args) =>
            {
                Assert.That(m.Name, Is.EqualTo("SyncTags"));
                Assert.That((List<Edition>)args[0], Is.Empty, "fallback-only refresh must not request media tag updates");
                return null;
            });
            var events = Stub<NzbDrone.Core.Messaging.Events.IEventAggregator>((_, _) => null);
            var logger = LogManager.GetCurrentClassLogger();
            var refreshEditions = new RefreshEditionService(editions, tags, null, null, logger);
            var refresh = new RefreshBookService(books, null, null, editions, null, null, refreshEditions, null, null, events, null,
                new EditionSelector(logger), null, null, logger);
            Assert.That(refresh.RefreshBookInfo(local, new List<Book> { remote }, null, false), Is.True);
            Assert.That(local.Overview, Is.EqualTo("English work description"));
            Assert.That(edition.Overview, Is.EqualTo(editionText));
            local.Editions = new List<Edition> { edition }; // simulate reloading the saved edition relationship
            Assert.That(refresh.RefreshBookInfo(local, new List<Book> { remote }, null, false), Is.False);
            Assert.That(writes, Is.Zero);
            Assert.That(Newtonsoft.Json.JsonConvert.SerializeObject(new { edition.Title, edition.Language, edition.NarratorNames, edition.Monitored, edition.ManualAdd, file.EditionId, file.Path, file.Quality }), Is.EqualTo(before));
        }

        [Test]
        public void provider_failure_does_not_fail_canonical_lookup()
        {
            var (proxy, calls) = Create(Fixture(), fail: true);
            var book = proxy.GetWorkInfo("hc:463439").Item2;
            Assert.That(book.Overview, Is.Null.Or.Empty);
            Assert.That(book.Editions, Is.Not.Empty);
            Assert.That(calls(), Is.EqualTo(1));
        }
    }
}
