using Newtonsoft.Json;
using NUnit.Framework;
using NzbDrone.Core.Books;

namespace Chaptarr.Core.Test.Books
{
    [TestFixture]
    public class BookOverviewFallbackSerializationFixture
    {
        [TestCase(false)]
        [TestCase(true)]
        public void transient_provenance_is_excluded_from_both_json_serializers(bool newtonsoft)
        {
            var book = new Book { Overview = "Work description", IsOverviewFallback = true };
            var json = newtonsoft ? JsonConvert.SerializeObject(book) : System.Text.Json.JsonSerializer.Serialize(book);
            Assert.That(json, Does.Not.Contain("IsOverviewFallback"));
            Assert.That(json, Does.Contain("Work description"));
            var restored = newtonsoft ? JsonConvert.DeserializeObject<Book>(json) : System.Text.Json.JsonSerializer.Deserialize<Book>(json);
            Assert.That(restored.IsOverviewFallback, Is.False);
            Assert.That(restored.Overview, Is.EqualTo(book.Overview));
            Assert.That(RefreshEntityCopy.CloneBook(book, includeEditions: false).IsOverviewFallback, Is.True, "explicit remote refresh clone must retain provenance");
        }

        [TestCase(false)]
        [TestCase(true)]
        public void serialized_input_cannot_set_transient_provenance(bool newtonsoft)
        {
            const string json = "{\"Overview\":\"Work description\",\"IsOverviewFallback\":true}";
            var book = newtonsoft ? JsonConvert.DeserializeObject<Book>(json) : System.Text.Json.JsonSerializer.Deserialize<Book>(json);
            Assert.That(book.IsOverviewFallback, Is.False);
            Assert.That(book.Overview, Is.EqualTo("Work description"));
        }
    }
}
