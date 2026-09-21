using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Net;
using System.Net.Http;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;
using System.Threading;
using NzbDrone.Common.Http;

namespace NzbDrone.Core.MetadataSource.Hardcover
{
    public interface IHardcoverDescriptionClient
    {
        string GetDescription(string canonicalWorkId);
    }

    public partial class HardcoverSearchClient
    {
        private const string DescriptionQuery = "query ChaptarrWorkDescription($id: Int!) { books(where: {id: {_eq: $id}}, limit: 1) { id description } }";
        private readonly object _descriptionLock = new object();
        private readonly Dictionary<int, (string Text, DateTime Expires)> _descriptions = new();
        private string _descriptionCredentialFingerprint;
        private DateTime _descriptionCooldown;
        internal Func<DateTime> DescriptionClock { get; set; } = () => DateTime.UtcNow;

        internal static bool TryParseDescriptionWorkId(string canonicalWorkId, out int id)
        {
            id = 0;
            return canonicalWorkId != null && Regex.IsMatch(canonicalWorkId, @"\Ahc:[1-9][0-9]*\z") &&
                int.TryParse(canonicalWorkId.Substring(3), NumberStyles.None, CultureInfo.InvariantCulture, out id);
        }

        // Optional enrichment: one bounded request, no search, no retries, no response/token logging.
        public string GetDescription(string canonicalWorkId)
        {
            if (!TryParseDescriptionWorkId(canonicalWorkId, out var id))
            {
                return null;
            }

            // Bound queued callers as well as HTTP time. Concurrent requests coalesce on this cache.
            if (!Monitor.TryEnter(_descriptionLock, TimeSpan.FromSeconds(9)))
            {
                return null;
            }

            try
            {
                var token = _configService.HardcoverApiToken;
                if (!_configService.HardcoverEnabled || string.IsNullOrWhiteSpace(token))
                {
                    return null;
                }

                var fingerprint = Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(token)));
                if (_descriptionCredentialFingerprint != fingerprint)
                {
                    _descriptions.Clear();
                    _descriptionCooldown = DateTime.MinValue;
                    _descriptionCredentialFingerprint = fingerprint;
                }

                var now = DescriptionClock();
                if (_descriptions.TryGetValue(id, out var cached) && cached.Expires > now)
                {
                    return cached.Text;
                }

                if (_descriptionCooldown > now)
                {
                    return null;
                }

                var request = new HttpRequestBuilder(HARDCOVER_ENDPOINT)
                    .SetHeader("Content-Type", "application/json")
                    .SetHeader("Accept", "application/json")
                    .Build();
                request.Method = HttpMethod.Post;
                request.AllowAutoRedirect = false;
                request.SuppressHttpError = true;
                request.LogHttpError = false;
                request.LogResponseContent = false;
                request.SuppressResponseContent = true;
                request.Headers.Add("Authorization", $"Bearer {token}");
                request.RequestTimeout = TimeSpan.FromSeconds(TIMEOUT_SECONDS);
                request.SetContent(JsonSerializer.Serialize(new { query = DescriptionQuery, variables = new { id } }));

                string text = null;
                try
                {
                    HttpResponse response;
                    try
                    {
                        response = _httpClient.Execute(request);
                    }
                    catch (HttpException ex)
                    {
                        response = ex.Response;
                    }

                    if (response == null || response.HasHttpError)
                    {
                        _descriptionCooldown = DescriptionClock().AddMinutes(1);
                        if (response?.StatusCode == HttpStatusCode.TooManyRequests)
                        {
                            var retryAfter = response.Headers["Retry-After"];
                            if (int.TryParse(retryAfter, out var seconds))
                            {
                                _descriptionCooldown = DescriptionClock().AddSeconds(Math.Clamp(seconds, 60, 3600));
                            }
                            else if (DateTimeOffset.TryParse(retryAfter, CultureInfo.InvariantCulture, DateTimeStyles.AssumeUniversal, out var until))
                            {
                                _descriptionCooldown = DescriptionClock().AddSeconds(Math.Clamp((until.UtcDateTime - DescriptionClock()).TotalSeconds, 60, 3600));
                            }
                        }
                    }
                    else
                    {
                        using var document = JsonDocument.Parse(response.Content);
                        var root = document.RootElement;
                        if (!root.TryGetProperty("errors", out _) &&
                            root.TryGetProperty("data", out var data) && data.ValueKind == JsonValueKind.Object &&
                            data.TryGetProperty("books", out var books) && books.ValueKind == JsonValueKind.Array && books.GetArrayLength() == 1)
                        {
                            var book = books[0];
                            if (book.GetProperty("id").GetInt32() == id &&
                                book.TryGetProperty("description", out var description) && description.ValueKind == JsonValueKind.String)
                            {
                                text = description.GetString();
                                if (string.IsNullOrWhiteSpace(text))
                                {
                                    text = null;
                                }
                            }
                        }
                    }
                }
                catch (Exception)
                {
                    // HTTP exceptions can contain authorization headers or provider text. Do not log them.
                    _descriptionCooldown = DescriptionClock().AddMinutes(1);
                }

                foreach (var expired in _descriptions.Where(pair => pair.Value.Expires <= now).Select(pair => pair.Key).ToList())
                {
                    _descriptions.Remove(expired);
                }

                if (_descriptions.Count >= 256)
                {
                    _descriptions.Remove(_descriptions.OrderBy(pair => pair.Value.Expires).First().Key);
                }

                _descriptions[id] = (text, DescriptionClock().AddMinutes(text == null ? 5 : 360));
                return text;
            }
            catch (Exception)
            {
                return null;
            }
            finally
            {
                Monitor.Exit(_descriptionLock);
            }
        }
    }
}
