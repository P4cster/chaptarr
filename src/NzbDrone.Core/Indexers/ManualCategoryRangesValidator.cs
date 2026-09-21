using FluentValidation;
using NzbDrone.Core.Indexers.Newznab;

namespace NzbDrone.Core.Indexers
{
    public class ManualCategoryRangesValidator : AbstractValidator<NewznabSettings>
    {
        public ManualCategoryRangesValidator()
        {
            RuleFor(c => c.AudiobookCategoryRanges).Must(ManualCategoryRanges.IsValid)
                .WithMessage("Use comma-separated positive integer IDs or inclusive ranges (a-b), with a <= b and IDs <= 2147483647.");
            RuleFor(c => c.EbookCategoryRanges).Must(ManualCategoryRanges.IsValid)
                .WithMessage("Use comma-separated positive integer IDs or inclusive ranges (a-b), with a <= b and IDs <= 2147483647.");
            RuleFor(c => c.EbookCategoryRanges)
                .Must((settings, ranges) => ManualCategoryRanges.DoNotOverlap(settings.AudiobookCategoryRanges, ranges))
                .WithMessage("Audiobook and ebook category ranges must not overlap.");
        }
    }
}
