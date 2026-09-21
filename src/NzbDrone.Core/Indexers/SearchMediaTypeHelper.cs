using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;
using NzbDrone.Core.Books;
using NzbDrone.Core.Indexers.Newznab;
using NzbDrone.Core.IndexerSearch.Definitions;

namespace NzbDrone.Core.Indexers
{
    internal static class SearchMediaTypeHelper
    {
        public static BookMediaType? GetRequestedMediaType(SearchCriteriaBase searchCriteria)
        {
            if (searchCriteria?.Books == null || searchCriteria.Books.Count == 0)
            {
                return null;
            }

            var mediaTypes = searchCriteria.Books
                .Where(book => book != null)
                .Select(book => book.MediaType)
                .Distinct()
                .ToList();

            return mediaTypes.Count == 1 ? mediaTypes[0] : null;
        }

        public static List<int> FilterCategoriesForMediaType(IEnumerable<int> categories, BookMediaType? mediaType, IEnumerable<NewznabCategory> advertisedCategories = null)
        {
            var configuredCategories = (categories ?? Enumerable.Empty<int>())
                .Distinct()
                .ToList();

            if (!mediaType.HasValue)
            {
                return configuredCategories;
            }

            // Caps are indexer-local. Never infer a native category's meaning from
            // its numeric suffix or add an advertised but unselected category.
            var customMediaTypes = (advertisedCategories ?? Enumerable.Empty<NewznabCategory>())
                .Where(category => category != null)
                .SelectMany(category => new[] { category }.Concat(category.Subcategories ?? Enumerable.Empty<NewznabCategory>()))
                .Where(category => category != null)
                .GroupBy(category => category.Id)
                .ToDictionary(group => group.Key, group => group.Select(category => ClassifyCustomCategory(category.Name)).Distinct().ToList());

            return configuredCategories
                .Where(category => CategoryMatchesMediaType(category, mediaType.Value) ||
                    (category >= 100000 && customMediaTypes.TryGetValue(category, out var types) &&
                     types.Count == 1 && types[0] == mediaType.Value))
                .ToList();
        }

        private static BookMediaType? ClassifyCustomCategory(string name)
        {
            // Recognize complete, bounded paths only, not substrings like
            // "Audio/Audiobook / Ebook". Conflicting duplicate IDs fail closed.
            if (name == null || name.Length > 64)
            {
                return null;
            }

            if (Regex.IsMatch(name, @"\AAudio/Audiobook(?: - [A-Z]{2})?\z", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant))
            {
                return BookMediaType.Audiobook;
            }

            if (Regex.IsMatch(name, @"\ABooks(?: - [A-Z]{2})?(?:/Ebook)?\z", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant))
            {
                // A selected broad Books category is not a release-format guarantee.
                // Normal release matching still applies.
                return BookMediaType.Ebook;
            }

            return null;
        }

        private static bool CategoryMatchesMediaType(int category, BookMediaType mediaType)
        {
            return mediaType switch
            {
                BookMediaType.Ebook => IsEbookCategory(category),
                BookMediaType.Audiobook => IsAudiobookCategory(category),
                _ => false,
            };
        }

        private static bool IsAudiobookCategory(int category)
        {
            return category >= 3000 && category < 4000;
        }

        private static bool IsEbookCategory(int category)
        {
            return category >= 7000 && category < 8000;
        }
    }
}
