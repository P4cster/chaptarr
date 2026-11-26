using System.Collections.Generic;
using NUnit.Framework;
using NzbDrone.Core.Books;
using NzbDrone.Core.Indexers;

namespace Chaptarr.Core.Test.Indexers
{
    [TestFixture]
    public class SearchMediaTypeHelperFixture
    {
        [Test]
        public void should_use_selected_audio_and_generic_book_categories_for_audiobook_searches()
        {
            var categories = new[] { 2000, 3000, 3010, 3030, 3040, 3050, 103000, 103130, 103999, 5000, 7000, 7020, 8010, 3030, 7000 };

            var filtered = SearchMediaTypeHelper.FilterCategoriesForMediaType(categories, BookMediaType.Audiobook);

            Assert.That(filtered, Is.EqualTo(new List<int> { 3000, 3010, 3030, 3040, 3050, 103000, 103130, 103999, 7000 }));
        }

        [Test]
        public void should_only_use_book_categories_for_ebook_searches()
        {
            var categories = new[] { 2000, 3000, 3030, 5000, 7000, 7010, 7020, 7030, 7040, 107000, 107100, 107999, 8010, 7020 };

            var filtered = SearchMediaTypeHelper.FilterCategoriesForMediaType(categories, BookMediaType.Ebook);

            Assert.That(filtered, Is.EqualTo(new List<int> { 7000, 7010, 7020, 7030, 7040, 107000, 107100, 107999 }));
        }

        [Test]
        public void should_keep_all_configured_categories_for_mixed_media_searches()
        {
            var categories = new[] { 2000, 3030, 7020, 7020, 103130, 107100 };

            var filtered = SearchMediaTypeHelper.FilterCategoriesForMediaType(categories, null);

            Assert.That(filtered, Is.EqualTo(new List<int> { 2000, 3030, 7020, 103130, 107100 }));
        }

        [TestCase(103000)]
        [TestCase(103130)]
        [TestCase(103999)]
        public void should_recognize_custom_audiobook_categories(int category)
        {
            var categories = new[] { category };

            var filtered = SearchMediaTypeHelper.FilterCategoriesForMediaType(categories, BookMediaType.Audiobook);

            Assert.That(filtered, Is.EqualTo(new List<int> { category }));
        }

        [TestCase(107000)]
        [TestCase(107100)]
        [TestCase(107999)]
        public void should_recognize_custom_ebook_categories(int category)
        {
            var categories = new[] { category };

            var filtered = SearchMediaTypeHelper.FilterCategoriesForMediaType(categories, BookMediaType.Ebook);

            Assert.That(filtered, Is.EqualTo(new List<int> { category }));
        }

        [TestCase(102999)]
        [TestCase(104000)]
        [TestCase(106999)]
        [TestCase(108000)]
        public void should_not_recognize_categories_outside_custom_ranges(int category)
        {
            var audioFiltered = SearchMediaTypeHelper.FilterCategoriesForMediaType(new[] { category }, BookMediaType.Audiobook);
            var ebookFiltered = SearchMediaTypeHelper.FilterCategoriesForMediaType(new[] { category }, BookMediaType.Ebook);

            Assert.That(audioFiltered, Is.Empty);
            Assert.That(ebookFiltered, Is.Empty);
        }
    }
}
