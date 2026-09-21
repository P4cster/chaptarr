using System.Collections.Generic;
using System.Linq;
using NUnit.Framework;
using NzbDrone.Core.Books;
using NzbDrone.Core.Indexers;
using NzbDrone.Core.Indexers.Newznab;
using NzbDrone.Core.Indexers.Torznab;
using NzbDrone.Core.IndexerSearch.Definitions;

namespace Chaptarr.Core.Test.Indexers
{
    [TestFixture]
    public class ManualCategoryRoutingFixture
    {
        private class Localization : NzbDrone.Core.Localization.ILocalizationService
        {
            public Dictionary<string, string> GetLocalizationDictionary() => new Dictionary<string, string>();
            public string GetLocalizedString(string phrase) => phrase;
            public string GetLocalizedString(string phrase, Dictionary<string, object> tokens) => phrase;
        }

        private class Capabilities : INewznabCapabilitiesProvider
        {
            public NewznabCapabilities GetCapabilities(NewznabSettings settings, int? proxyId) => new NewznabCapabilities
            {
                SupportedSearchParameters = new[] { "q" },
                SupportedBookSearchParameters = new[] { "author", "title" }
            };
        }

        private static void Set(NewznabSettings settings, string name, object value)
        {
            var property = settings.GetType().GetProperty(name);
            Assert.That(property, Is.Not.Null, "Missing settings contract: " + name);
            property.SetValue(settings, value);
        }

        private static NewznabRequestGenerator Generator(bool torrent)
        {
            var generator = torrent ? new TorznabRequestGenerator(new Capabilities()) : new NewznabRequestGenerator(new Capabilities());
            generator.Settings = torrent ? new TorznabSettings() : new NewznabSettings();
            generator.Settings.BaseUrl = "http://indexer.invalid";
            generator.Settings.Categories = new[] { 42, 50, 60, 73, 7020, 42 };
            generator.PageSize = 50;
            generator.MaxPages = 2;
            return generator;
        }

        private static BookSearchCriteria Criteria(BookMediaType type) => new BookSearchCriteria
        {
            Author = new Author { Name = "Fixture Author" },
            BookTitle = "Fixture Book",
            Books = new List<Book> { new Book { MediaType = type } }
        };

        private static void AssertCategories(IndexerPageableRequestChain chain, string expected)
        {
            var urls = chain.GetAllTiers().SelectMany(p => p).Select(r => r.Url.ToString()).ToList();
            Assert.That(urls, Is.Not.Empty);
            foreach (var url in urls)
            {
                Assert.That(url, Does.Contain("&cat=" + expected + "&"));
            }
        }

        [TestCase(false)]
        [TestCase(true)]
        [NonParallelizable]
        public void schema_json_roundtrip_keeps_opt_in_and_separate_ranges(bool torrent)
        {
            var localizationField = typeof(Chaptarr.Http.ClientSchema.SchemaBuilder).GetField("_localizationService", System.Reflection.BindingFlags.Static | System.Reflection.BindingFlags.NonPublic);
            var previous = localizationField.GetValue(null);
            var localization = new Localization();
            try
            {
                localizationField.SetValue(null, localization);
                var settings = Generator(torrent).Settings;
                settings.UseManualCategoryRanges = true;
                settings.AudiobookCategoryRanges = "42-60";
                settings.EbookCategoryRanges = "73, 7000-7999";
                var schema = Chaptarr.Http.ClientSchema.SchemaBuilder.ToSchema(settings);
                Assert.That(schema.Single(f => f.Name == "useManualCategoryRanges").Type, Is.EqualTo("checkbox"));
                Assert.That(schema.Single(f => f.Name == "audiobookCategoryRanges").Type, Is.EqualTo("textbox"));
                Assert.That(schema.Single(f => f.Name == "ebookCategoryRanges").Type, Is.EqualTo("textbox"));
                var wire = System.Text.Json.JsonSerializer.Serialize(schema);
                var fields = System.Text.Json.JsonSerializer.Deserialize<List<Chaptarr.Http.ClientSchema.Field>>(wire);
                var restored = (NewznabSettings)Chaptarr.Http.ClientSchema.SchemaBuilder.ReadFromSchema(fields, settings.GetType());
                Assert.That(restored.UseManualCategoryRanges, Is.True);
                Assert.That(restored.AudiobookCategoryRanges, Is.EqualTo("42-60"));
                Assert.That(restored.EbookCategoryRanges, Is.EqualTo("73, 7000-7999"));
                Assert.That(restored.Categories, Is.EqualTo(settings.Categories));
                Assert.That(restored.Validate().IsValid, Is.True);
            }
            finally
            {
                localizationField.SetValue(null, previous);
            }
        }

        [TestCase(false)]
        [TestCase(true)]
        public void manual_mode_is_opt_in_and_toggle_preserves_ranges(bool torrent)
        {
            var generator = Generator(torrent);
            Assert.That(generator.Settings.UseManualCategoryRanges, Is.False);
            generator.Settings.AudiobookCategoryRanges = "7020";
            generator.Settings.EbookCategoryRanges = "42-60";
            AssertCategories(generator.GetSearchRequests(Criteria(BookMediaType.Ebook)), "7020");
            generator.Settings.UseManualCategoryRanges = true;
            AssertCategories(generator.GetSearchRequests(Criteria(BookMediaType.Audiobook)), "7020");
            AssertCategories(generator.GetSearchRequests(Criteria(BookMediaType.Ebook)), "42,50,60");
            generator.Settings.UseManualCategoryRanges = false;
            AssertCategories(generator.GetSearchRequests(Criteria(BookMediaType.Ebook)), "7020");
            Assert.That(generator.Settings.AudiobookCategoryRanges, Is.EqualTo("7020"));
        }

        [TestCase(false)]
        [TestCase(true)]
        public void empty_unmatched_invalid_and_unknown_medium_never_broaden(bool torrent)
        {
            var generator = Generator(torrent);
            generator.Settings.UseManualCategoryRanges = true;
            foreach (var range in new[] { null, "", " ", "1-41, 61-72", "0", "42,", "1-2147483648" })
            {
                generator.Settings.AudiobookCategoryRanges = range;
                Assert.That(generator.GetSearchRequests(Criteria(BookMediaType.Audiobook)).GetAllTiers().SelectMany(p => p), Is.Empty, range);
            }

            generator.Settings.AudiobookCategoryRanges = "1-2147483647";
            generator.Settings.EbookCategoryRanges = "";
            Assert.That(generator.Settings.Validate().IsValid, Is.True);
            AssertCategories(generator.GetSearchRequests(Criteria(BookMediaType.Audiobook)), "42,50,60,73,7020");
            Assert.That(generator.GetSearchRequests(Criteria(BookMediaType.Ebook)).GetAllTiers().SelectMany(p => p), Is.Empty);
            Assert.That(generator.GetSearchRequests(Criteria((BookMediaType)999)).GetAllTiers().SelectMany(p => p), Is.Empty);
            var criteria = Criteria(BookMediaType.Audiobook);
            criteria.Books = null;
            Assert.That(generator.GetSearchRequests(criteria).GetAllTiers().SelectMany(p => p), Is.Empty);
            generator.Settings.Categories = null;
            Assert.That(generator.GetSearchRequests(Criteria(BookMediaType.Audiobook)).GetAllTiers().SelectMany(p => p), Is.Empty);
        }

        [TestCase(false)]
        [TestCase(true)]
        public void rss_and_author_keep_all_selected_even_with_manual_ranges(bool torrent)
        {
            var generator = Generator(torrent);
            generator.Settings.UseManualCategoryRanges = true;
            generator.Settings.AudiobookCategoryRanges = "42";
            generator.Settings.EbookCategoryRanges = "73";
            AssertCategories(generator.GetRecentRequests(), "42,50,60,73,7020");
            AssertCategories(generator.GetSearchRequests(new AuthorSearchCriteria
            {
                Author = new Author { Name = "Fixture Author" },
                Books = new List<Book> { new Book { MediaType = BookMediaType.Audiobook } }
            }), "42,50,60,73,7020");
        }

        [TestCase(null)]
        [TestCase("")]
        [TestCase(" 42 - 60 , 73 ")]
        [TestCase("42-60,50-73,42")]
        [TestCase("1-2147483647")]
        public void valid_ranges_include_whitespace_duplicates_and_full_integer_interval(string ranges)
        {
            var settings = Generator(false).Settings;
            settings.AudiobookCategoryRanges = ranges;
            Assert.That(settings.Validate().IsValid, Is.True);
        }

        [Test]
        public void matching_does_not_expand_ranges_and_preserves_selected_order()
        {
            Assert.That(ManualCategoryRanges.Filter(new[] { int.MaxValue, 1, 73, 73, 0, -1 }, BookMediaType.Audiobook, "1-2147483647", ""),
                Is.EqualTo(new[] { int.MaxValue, 1, 73 }));
            Assert.That(ManualCategoryRanges.Filter(new[] { 42 }, null, "42", ""), Is.Empty);
        }

        [Test]
        [NonParallelizable]
        public void no_match_feedback_mentions_manual_settings_without_values_or_urls()
        {
            var previous = NLog.LogManager.Configuration;
            var target = new NLog.Targets.MemoryTarget { Layout = "${message}" };
            var config = new NLog.Config.LoggingConfiguration();
            config.AddRule(NLog.LogLevel.Warn, NLog.LogLevel.Fatal, target);
            try
            {
                NLog.LogManager.Configuration = config;
                var generator = Generator(false);
                generator.Settings.UseManualCategoryRanges = true;
                generator.GetSearchRequests(Criteria(BookMediaType.Audiobook));
                Assert.That(target.Logs.Single(), Does.Contain("manual category ranges"));
                Assert.That(target.Logs.Single(), Does.Not.Contain("indexer.invalid"));
            }
            finally
            {
                NLog.LogManager.Configuration = previous;
            }
        }

        [Test]
        public void settings_field_order_is_unique_and_help_describes_both_modes()
        {
            var fields = typeof(TorznabSettings).GetProperties()
                .Select(p => (NzbDrone.Core.Annotations.FieldDefinitionAttribute)System.Attribute.GetCustomAttribute(p, typeof(NzbDrone.Core.Annotations.FieldDefinitionAttribute)))
                .Where(a => a != null).ToList();
            Assert.That(fields.Select(f => f.Order).Distinct().Count(), Is.EqualTo(fields.Count));
            var help = fields.Single(f => f.Label == "Categories").HelpText;
            Assert.That(help, Does.Contain("manual"));
            Assert.That(help, Does.Contain("100000"));
            Assert.That(help, Does.Contain("Books - DE/Ebook"));
            Assert.That(help, Does.Contain("64"));
        }

        [TestCase(false)]
        [TestCase(true)]
        public void invalid_ranges_are_rejected_server_side_even_when_disabled(bool torrent)
        {
            foreach (var value in new[] { "0", "-1", "2-1", "2147483648", "1-2147483648", "1,,2", "1,", "a", "1-2-3", "+2", "1.5", "1;2" })
            {
                var settings = Generator(torrent).Settings;
                Set(settings, "AudiobookCategoryRanges", value);
                Assert.That(settings.Validate().IsValid, Is.False, value);
                Set(settings, "AudiobookCategoryRanges", "");
                Set(settings, "EbookCategoryRanges", value);
                Assert.That(settings.Validate().IsValid, Is.False, value);
            }
        }

        [TestCase(false)]
        [TestCase(true)]
        public void overlapping_media_ranges_are_rejected_and_requests_fail_closed(bool torrent)
        {
            var generator = Generator(torrent);
            Set(generator.Settings, "UseManualCategoryRanges", true);
            Set(generator.Settings, "AudiobookCategoryRanges", "1-60");
            Set(generator.Settings, "EbookCategoryRanges", "60-100");
            Assert.That(generator.Settings.Validate().IsValid, Is.False);
            Assert.That(generator.GetSearchRequests(Criteria(BookMediaType.Audiobook)).GetAllTiers().SelectMany(p => p), Is.Empty);
        }

        [TestCase(false)]
        [TestCase(true)]
        public void manual_ranges_intersect_selected_native_ids_in_all_tiers(bool torrent)
        {
            var generator = Generator(torrent);
            Set(generator.Settings, "UseManualCategoryRanges", true);
            Set(generator.Settings, "AudiobookCategoryRanges", "42-60");
            Set(generator.Settings, "EbookCategoryRanges", "73, 7000-7999");
            AssertCategories(generator.GetSearchRequests(Criteria(BookMediaType.Audiobook)), "42,50,60");
            AssertCategories(generator.GetSearchRequests(Criteria(BookMediaType.Ebook)), "73,7020");
        }
    }
}
