using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using NzbDrone.Core.Books;

namespace NzbDrone.Core.Indexers
{
    public static class ManualCategoryRanges
    {
        // Parse intervals, never expand them into IDs (even 1-2147483647).
        private static bool TryParse(string value, out List<(int Start, int End)> ranges)
        {
            ranges = new List<(int Start, int End)>();
            if (string.IsNullOrWhiteSpace(value))
            {
                return true;
            }

            foreach (var entry in value.Split(','))
            {
                var bounds = entry.Split('-');
                if (bounds.Length > 2 || !TryId(bounds[0], out var start))
                {
                    return false;
                }

                var end = start;
                if (bounds.Length == 2 && (!TryId(bounds[1], out end) || end < start))
                {
                    return false;
                }

                ranges.Add((start, end));
            }

            return true;
        }

        private static bool TryId(string value, out int id)
        {
            return int.TryParse(value.Trim(), NumberStyles.None, CultureInfo.InvariantCulture, out id) && id > 0;
        }

        public static bool IsValid(string value) => TryParse(value, out _);

        public static bool DoNotOverlap(string audiobookRanges, string ebookRanges)
        {
            return !TryParse(audiobookRanges, out var audio) || !TryParse(ebookRanges, out var ebooks) ||
                !audio.Any(a => ebooks.Any(e => a.Start <= e.End && e.Start <= a.End));
        }

        public static List<int> Filter(IEnumerable<int> selected, BookMediaType? medium, string audiobookRanges, string ebookRanges)
        {
            if (!TryParse(audiobookRanges, out var audio) || !TryParse(ebookRanges, out var ebooks) ||
                audio.Any(a => ebooks.Any(e => a.Start <= e.End && e.Start <= a.End)))
            {
                return new List<int>();
            }

            var ranges = medium == BookMediaType.Audiobook ? audio : medium == BookMediaType.Ebook ? ebooks : new List<(int Start, int End)>();
            return (selected ?? Array.Empty<int>()).Where(id => ranges.Any(range => id >= range.Start && id <= range.End)).Distinct().ToList();
        }
    }
}
