using System;
using System.Collections.Generic;
using System.Linq;
using Chaptarr.Api.V1.Indexers;
using NLog;
using NUnit.Framework;
using NzbDrone.Core.Books;
using NzbDrone.Core.DecisionEngine;
using NzbDrone.Core.Indexers.Newznab;
using NzbDrone.Core.Indexers.Torznab;
using NzbDrone.Core.IndexerSearch.Definitions;
using NzbDrone.Core.Parser;
using NzbDrone.Core.Parser.Model;
using NzbDrone.Core.Qualities;

namespace Chaptarr.Core.Test.Indexers
{
    [TestFixture(false)]
    [TestFixture(true)]
    public class NativeGermanCategoriesFixture
    {
        private readonly bool _torznab;

        public NativeGermanCategoriesFixture(bool torznab)
        {
            _torznab = torznab;
        }

        private sealed class Capabilities : INewznabCapabilitiesProvider
        {
            public NewznabCapabilities GetCapabilities(NewznabSettings settings, int? proxyId)
            {
                return new NewznabCapabilities();
            }
        }

        [TestCase(BookMediaType.Audiobook, "103130,107100,3000,3030,3999,7000,7020,7999,8010", "103130,3000,3030,3999")]
        [TestCase(BookMediaType.Ebook, "103130,107100,3000,3030,3999,7000,7020,7999,8010", "107100,7000,7020,7999")]
        [TestCase(BookMediaType.Audiobook, "3030,7020", "3030")]
        [TestCase(BookMediaType.Ebook, "3030,7020", "7020")]
        [TestCase(BookMediaType.Audiobook, "107100,7020,8010", "")]
        [TestCase(BookMediaType.Ebook, "103130,3030,8010", "")]
        [TestCase(BookMediaType.Audiobook, "103130", "103130")]
        [TestCase(BookMediaType.Ebook, "107100", "107100")]
        [TestCase(BookMediaType.Audiobook, "8010,99999", "")]
        [TestCase(BookMediaType.Ebook, "", "")]
        [TestCase(null, "103130,107100,8010,103130", "103130,107100,8010")]
        public void generated_requests_preserve_selected_media_scope(BookMediaType? mediaType, string selected, string expected)
        {
            NewznabRequestGenerator generator = _torznab
                ? new TorznabRequestGenerator(new Capabilities())
                : new NewznabRequestGenerator(new Capabilities());
            generator.Settings = new NewznabSettings
            {
                BaseUrl = "https://indexer.invalid",
                Categories = selected.Length == 0 ? Array.Empty<int>() : selected.Split(',').Select(int.Parse).ToArray()
            };
            generator.MaxPages = 1;
            var criteria = new BookSearchCriteria
            {
                Author = new Author { Name = "Example Author" },
                BookTitle = "Example Title",
                Books = mediaType.HasValue ? new List<Book> { new Book { MediaType = mediaType.Value } } : new List<Book>()
            };
            var urls = generator.GetSearchRequests(criteria).GetAllTiers().SelectMany(tier => tier)
                .Select(request => request.Url.ToString()).ToList();
            if (expected.Length == 0)
            {
                Assert.That(urls, Is.Empty);
                return;
            }

            Assert.That(urls, Has.Count.EqualTo(5));
            foreach (var url in urls)
            {
                var categories = new Uri(url).Query.TrimStart('?').Split('&').Single(part => part.StartsWith("cat=", StringComparison.Ordinal));
                Assert.That(Uri.UnescapeDataString(categories), Is.EqualTo("cat=" + expected));
            }
        }

        [TestCase(103130, true)]
        [TestCase(107100, false)]
        [TestCase(3030, true)]
        [TestCase(7020, false)]
        [TestCase(8010, false)]
        public void category_only_quality_and_resource_use_correct_media_type(int category, bool audio)
        {
            var categories = new List<int> { category };
            var quality = QualityParser.ParseQuality("Example Title", categories: categories);
            Assert.That(quality.Quality, Is.EqualTo(audio ? Quality.UnknownAudio : Quality.Unknown));
            Assert.That(new DownloadDecision(new RemoteBook
            {
                Release = new ReleaseInfo { Title = "Example Title", Categories = categories },
                ParsedBookInfo = new ParsedBookInfo { Quality = quality }
            }).ToResource().FormatType, Is.EqualTo(audio ? "audiobook" : "ebook"));
        }

        [TestCase(103130, "audiobook")]
        [TestCase(107100, "ebook")]
        public void resource_without_parsed_info_uses_native_category(int category, string expected)
        {
            Assert.That(new DownloadDecision(new RemoteBook
            {
                Release = new ReleaseInfo { Title = "Example Title", Categories = new List<int> { category } }
            }).ToResource().FormatType, Is.EqualTo(expected));
        }

        [TestCase(103130, 3130, BookMediaType.Audiobook)]
        [TestCase(107100, 7100, BookMediaType.Ebook)]
        public void comparer_already_scores_native_category_like_normalized_range(int native, int standard, BookMediaType mediaType)
        {
            DownloadDecision Decision(int category) => new DownloadDecision(new RemoteBook
            {
                Author = new Author { Name = "Example Author" },
                Books = new List<Book> { new Book { MediaType = mediaType } },
                Release = new ReleaseInfo { Title = "Example Title", Categories = new List<int> { category } },
                ParsedBookInfo = new ParsedBookInfo { Quality = new QualityModel(mediaType == BookMediaType.Ebook ? Quality.EPUB : Quality.MP3) }
            });
            var comparer = new DownloadDecisionComparer(ConfigServiceTestProxy.Create(), null, null, LogManager.GetCurrentClassLogger());
            var score = typeof(DownloadDecisionComparer).GetMethod("GetNativeCategoryScore", System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Static);
            Assert.That(score.Invoke(null, new object[] { Decision(native).RemoteBook }), Is.EqualTo(score.Invoke(null, new object[] { Decision(standard).RemoteBook })));
            Assert.That(comparer.Compare(Decision(native), Decision(8010)), Is.GreaterThan(0));
        }
    }
}
