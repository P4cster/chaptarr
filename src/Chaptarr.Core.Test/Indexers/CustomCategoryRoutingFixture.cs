using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Net;
using System.Reflection;
using NUnit.Framework;
using NzbDrone.Common.Http;
using NzbDrone.Core.Books;
using NzbDrone.Core.Indexers;
using NzbDrone.Core.Indexers.Newznab;
using NzbDrone.Core.Indexers.Torznab;
using NzbDrone.Core.IndexerSearch.Definitions;

namespace Chaptarr.Core.Test.Indexers
{
    [TestFixture]
    public class CustomCategoryRoutingFixture
    {
        private class CapturedCapabilities : INewznabCapabilitiesProvider
        {
            public NewznabCapabilities Value { get; set; }

            public NewznabCapabilities GetCapabilities(NewznabSettings settings, int? proxyId) => Value;
        }

        private CapturedCapabilities _provider;

        [SetUp]
        public void SetUp()
        {
            // Exercise the production caps parser without making an HTTP request.
            var response = new HttpResponse(new HttpRequest("http://indexer.invalid/api?t=caps"),
                new HttpHeader(),
                File.ReadAllBytes(Path.Combine(TestContext.CurrentContext.TestDirectory, "Fixtures", "routing-caps.xml")), HttpStatusCode.OK);
            var parse = typeof(NewznabCapabilitiesProvider).GetMethod("ParseCapabilities", BindingFlags.Instance | BindingFlags.NonPublic);
            _provider = new CapturedCapabilities
            {
                Value = (NewznabCapabilities)parse.Invoke(new NewznabCapabilitiesProvider(new NzbDrone.Common.Cache.CacheManager(), null, null), new object[] { response })
            };
        }

        private NewznabRequestGenerator Generator(bool torznab, params int[] selected)
        {
            var generator = torznab ? new TorznabRequestGenerator(_provider) : new NewznabRequestGenerator(_provider);
            generator.Settings = new NewznabSettings { BaseUrl = "http://indexer.invalid", Categories = selected };
            generator.MaxPages = 2;
            generator.PageSize = 50;
            return generator;
        }

        private static BookSearchCriteria Criteria(BookMediaType type)
        {
            return new BookSearchCriteria
            {
                Author = new Author { Name = "Fixture Author" },
                BookTitle = "Fixture Book",
                Books = new List<Book> { new Book { MediaType = type } }
            };
        }

        private static void AssertCategories(IndexerPageableRequestChain chain, string expected)
        {
            var requests = chain.GetAllTiers().SelectMany(page => page).ToList();
            Assert.That(requests, Is.Not.Empty);
            foreach (var request in requests)
            {
                var url = request.Url.ToString();
                TestContext.Out.WriteLine(url);
                Assert.That(url, Does.Contain("&cat=" + expected + "&"));
            }
        }

        [Test]
        public void unrecognized_media_type_does_not_default_to_audio()
        {
            Assert.That(Generator(false, 3030, 7020, 103130, 107100)
                .GetSearchRequests(Criteria((BookMediaType)999)).GetAllTiers().SelectMany(page => page), Is.Empty);
        }

        [Test]
        [NonParallelizable]
        public void skipped_search_emits_actionable_feedback_without_url()
        {
            var previous = NLog.LogManager.Configuration;
            var target = new NLog.Targets.MemoryTarget { Layout = "${message}" };
            var config = new NLog.Config.LoggingConfiguration();
            config.AddRule(NLog.LogLevel.Warn, NLog.LogLevel.Fatal, target);
            try
            {
                NLog.LogManager.Configuration = config;
                Assert.That(Generator(false, 107100).GetSearchRequests(Criteria(BookMediaType.Audiobook)).GetAllTiers().SelectMany(page => page), Is.Empty);
                Assert.That(target.Logs.Single(), Does.Contain("no selected categories match Audiobook"));
                Assert.That(target.Logs.Single(), Does.Contain("no book request was sent"));
                Assert.That(target.Logs.Single(), Does.Not.Contain("indexer.invalid"));
            }
            finally
            {
                NLog.LogManager.Configuration = previous;
            }
        }

        [TestCase(false)]
        [TestCase(true)]
        public void book_search_without_one_known_medium_fails_closed(bool torznab)
        {
            var criteria = Criteria(BookMediaType.Audiobook);
            criteria.Books = null;
            Assert.That(Generator(torznab, 103130, 107100).GetSearchRequests(criteria).GetAllTiers().SelectMany(page => page), Is.Empty);
            criteria.Books = new List<Book> { new Book { MediaType = BookMediaType.Audiobook }, new Book { MediaType = BookMediaType.Ebook } };
            Assert.That(Generator(torznab, 103130, 107100).GetSearchRequests(criteria).GetAllTiers().SelectMany(page => page), Is.Empty);
        }

        [TestCase(false)]
        [TestCase(true)]
        public void selected_single_medium_never_falls_back_to_unselected_categories(bool torznab)
        {
            foreach (var type in new[] { BookMediaType.Audiobook, BookMediaType.Ebook })
            {
                var id = type == BookMediaType.Audiobook ? 103130 : 107100;
                var other = type == BookMediaType.Audiobook ? BookMediaType.Ebook : BookMediaType.Audiobook;
                AssertCategories(Generator(torznab, id, id).GetSearchRequests(Criteria(type)), id.ToString());
                Assert.That(Generator(torznab, id).GetSearchRequests(Criteria(other)).GetAllTiers().SelectMany(page => page), Is.Empty);
                Assert.That(Generator(torznab).GetSearchRequests(Criteria(type)).GetAllTiers().SelectMany(page => page), Is.Empty);
            }
        }

        [TestCase(false)]
        [TestCase(true)]
        public void unknown_missing_and_conflicting_caps_fail_closed(bool torznab)
        {
            foreach (var name in new[] { null, "Other", "Audio", "Audio/MP3", "Books/Mags", "Books/Comics", "Audio/Audiobook / Ebook", "Books - DE/Audio", "Books - DE extra", "Books\n" })
            {
                _provider.Value.Categories = new List<NewznabCategory> { new NewznabCategory { Id = 103130, Name = name } };
                foreach (var type in new[] { BookMediaType.Audiobook, BookMediaType.Ebook })
                {
                    Assert.That(Generator(torznab, 103130).GetSearchRequests(Criteria(type)).GetAllTiers().SelectMany(page => page), Is.Empty, name);
                }
            }

            _provider.Value.Categories = null;
            Assert.That(Generator(torznab, 103130, 107100).GetSearchRequests(Criteria(BookMediaType.Ebook)).GetAllTiers().SelectMany(page => page), Is.Empty);
            _provider.Value.Categories = new List<NewznabCategory>();
            Assert.That(Generator(torznab, 103130, 107100).GetSearchRequests(Criteria(BookMediaType.Audiobook)).GetAllTiers().SelectMany(page => page), Is.Empty);
            foreach (var conflictingName in new[] { "Books/Ebook", "Unknown" })
            {
                _provider.Value.Categories = new List<NewznabCategory>
                {
                    new NewznabCategory { Id = 103130, Name = "Audio/Audiobook" },
                    new NewznabCategory { Id = 103130, Name = conflictingName }
                };
                foreach (var type in new[] { BookMediaType.Audiobook, BookMediaType.Ebook })
                {
                    Assert.That(Generator(torznab, 103130).GetSearchRequests(Criteria(type)).GetAllTiers().SelectMany(page => page), Is.Empty);
                }
            }
        }

        [TestCase(false)]
        [TestCase(true)]
        public void semantics_are_per_indexer_not_numeric_suffixes(bool torznab)
        {
            _provider.Value.Categories = new List<NewznabCategory>
            {
                new NewznabCategory { Id = 103130, Name = "Books/EBook" },
                new NewznabCategory { Id = 107100, Name = "Audio/Audiobook - FR" }
            };
            AssertCategories(Generator(torznab, 103130, 107100).GetSearchRequests(Criteria(BookMediaType.Ebook)), "103130");
            AssertCategories(Generator(torznab, 103130, 107100).GetSearchRequests(Criteria(BookMediaType.Audiobook)), "107100");
        }

        [TestCase(false)]
        [TestCase(true)]
        public void recognized_child_paths_keep_only_selected_ids(bool torznab)
        {
            _provider.Value.Categories = new List<NewznabCategory>
            {
                new NewznabCategory
                {
                    Id = 7000, Name = "Books", Subcategories = new List<NewznabCategory>
                    {
                        new NewznabCategory { Id = 190020, Name = "Books - DE/Ebook" },
                        new NewznabCategory { Id = 190021, Name = "Books/Ebook" }
                    }
                }
            };
            AssertCategories(Generator(torznab, 190020).GetSearchRequests(Criteria(BookMediaType.Ebook)), "190020");
            Assert.That(Generator(torznab, 190020).GetSearchRequests(Criteria(BookMediaType.Audiobook)).GetAllTiers().SelectMany(page => page), Is.Empty);
        }

        [TestCase(false)]
        [TestCase(true)]
        public void standard_routing_and_all_request_tiers_are_preserved(bool torznab)
        {
            _provider.Value.Categories = null;
            _provider.Value.SupportedBookSearchParameters = new[] { "author", "title" };
            foreach (var type in new[] { BookMediaType.Audiobook, BookMediaType.Ebook })
            {
                var chain = Generator(torznab, 3000, 3030, 7000, 7020, 8010).GetSearchRequests(Criteria(type));
                AssertCategories(chain, type == BookMediaType.Audiobook ? "3000,3030" : "7000,7020");
                var urls = chain.GetAllTiers().SelectMany(page => page).Select(request => request.Url.ToString()).ToList();
                Assert.That(urls.Any(url => url.Contains("?t=book&")), Is.True);
                Assert.That(urls.Any(url => url.Contains("?t=search&")), Is.True);
                Assert.That(urls.Any(url => url.Contains("&offset=50&")), Is.True);
            }
        }

        [TestCase(false)]
        [TestCase(true)]
        public void custom_ids_are_preserved_in_book_endpoint_too(bool torznab)
        {
            _provider.Value.SupportedBookSearchParameters = new[] { "author", "title" };
            AssertCategories(Generator(torznab, 103130, 107100).GetSearchRequests(Criteria(BookMediaType.Audiobook)), "103130");
            AssertCategories(Generator(torznab, 103130, 107100).GetSearchRequests(Criteria(BookMediaType.Ebook)), "107100");
        }

        [TestCase(false)]
        [TestCase(true)]
        public void mixed_author_and_rss_keep_all_selected_categories(bool torznab)
        {
            var generator = Generator(torznab, 103130, 107100, 8010);
            var author = new AuthorSearchCriteria
            {
                Author = new Author { Name = "Fixture Author" },
                Books = new List<Book> { new Book { MediaType = BookMediaType.Audiobook }, new Book { MediaType = BookMediaType.Ebook } }
            };
            AssertCategories(generator.GetSearchRequests(author), "103130,107100,8010");
            author.Books = null;
            AssertCategories(generator.GetSearchRequests(author), "103130,107100,8010");
            AssertCategories(generator.GetRecentRequests(), "103130,107100,8010");
            _provider.Value.SupportedBookSearchParameters = null;
            AssertCategories(generator.GetRecentRequests(), "103130,107100,8010");
        }

        [TestCase(false, BookMediaType.Audiobook, "103130")]
        [TestCase(false, BookMediaType.Ebook, "107100")]
        [TestCase(true, BookMediaType.Audiobook, "103130")]
        [TestCase(true, BookMediaType.Ebook, "107100")]
        public void captured_custom_pair_preserves_native_ids(bool torznab, BookMediaType type, string expected)
        {
            AssertCategories(Generator(torznab, 103130, 107100).GetSearchRequests(Criteria(type)), expected);
        }
    }
}
