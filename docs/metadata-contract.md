# Title search and related movie contract

Development Video uses these existing read methods from selected-list title
context menus and explicit [movie/show search dialogs](title-search.md). The
dialogs accept keyboard input and retain results only for the current interaction;
they allocate no search URL or persistent search-history record. Public Preview
remains synthetic. Synthetic responses exercise request construction and result
handling. Live search behavior, account limits and navigation on the TV remain to
be checked. [Selected-title discovery](title-discovery.md)

## Primary evidence

The official `trakt/trakt-api` search and related endpoint descriptions were
rechecked on 30 November 2026. The wrapper and metadata schemas below reference
revision `030a5e3cb6aacb11508f250865c0b907ab17b2ed`.

- `GET /search/:type` documents pagination, relevance order, literal operator escaping and the `fields=title` option for movies and shows. The adjacent query schema explicitly declares `query`. [Search contract](https://github.com/trakt/trakt-api/blob/b2308e4a078e4f4779871580bc7895f0e8b6a98d/projects/api/src/contracts/search/index.ts)
- `GET /movies/:id/related` returns paginated movie metadata. HomeFX requests default ranking. Trakt describes the optional `personalized=true` ranking as VIP. [Related movies contract](https://github.com/trakt/trakt-api/blob/e9bf8194b515170fc06ee963e69bccd15a006f2e/projects/api/src/contracts/movies/index.ts)
- Search wrappers include type, score and nullable movie or show objects. A null metadata object fails the result. [Movie search wrapper](https://github.com/trakt/trakt-api/blob/030a5e3cb6aacb11508f250865c0b907ab17b2ed/projects/api/src/contracts/search/schema/response/searchMovieResponseSchema.ts) · [Show search wrapper](https://github.com/trakt/trakt-api/blob/030a5e3cb6aacb11508f250865c0b907ab17b2ed/projects/api/src/contracts/search/schema/response/searchShowResponseSchema.ts)
- Basic metadata supplies title, optional year and IDs. Dates require extended metadata, and images have their own extension. [Movie metadata](https://github.com/trakt/trakt-api/blob/030a5e3cb6aacb11508f250865c0b907ab17b2ed/projects/api/src/contracts/_internal/response/movieResponseSchema.ts) · [Show metadata](https://github.com/trakt/trakt-api/blob/030a5e3cb6aacb11508f250865c0b907ab17b2ed/projects/api/src/contracts/_internal/response/showResponseSchema.ts)

Original HomeFX code and synthetic fixtures implement the subset below. API access
and rights to service data or artwork remain subject to the service's terms. The
HomeFX license covers its own code, and this candidate uses the existing Trakt
connection. Live endpoint entitlement remains unverified.

## Runtime API and bounds

`Client.search_titles(query, kind="movie")` accepts only `movie` or `show`.
`search_arguments` rejects non-string, empty, whitespace-only, and over-128-character
queries before requests, including before session refresh. All Unicode categories
beginning with `C` are rejected (controls, format characters, surrogates, private-use,
and unassigned characters). Leading and trailing whitespace is stripped; interior
spacing and Unicode letters are preserved. There is no lowercasing or fuzzy match
expansion. Unsupported kinds fail before requests.

Each search operator character in `+ - & | ! ( ) { } [ ] ^ " ~ * ? : /` and literal
backslash is escaped with a preceding backslash. `urlencode` then encodes the query.
The escaped text before URL encoding is at most 256 characters. The route is
`/search/movie` or `/search/show` with exactly `query`, `fields=title`, `page`,
and `limit` parameters.
The client constructs the fixed endpoint and escapes the title as literal text.
Trakt still decides which matches to return and how to rank them.

`Client.related_movies(trakt_id)` accepts a positive integer below `2**63`, rejects
booleans/string IDs, and calls `/movies/{id}/related` with only `page` and `limit`.
Neither method requests `extended`, `images`, or personalized ranking. Both use the
existing authenticated GET transport and bounded pagination (default 100 per page,
20 pages, 2,000 items). A full page without pagination-count evidence, invalid page
headers, a missing or changed previously declared page count, duplicate identities,
a later page failure, or exceeded bounds fails the
whole result.

Basic title/identity/year shape is validated before client results return. Titles
must be nonblank, at most 1,024 characters, and contain no category-C characters.
Years may be missing or null. When present, they must be integers from 1 to 9999.
Normalization preserves server ordering and discards extra metadata fields.

`Session.READS` includes both operations. `Library.search_titles(query, kind)` and
`Library.related_movies(id)` normalize to rows containing `kind`, `trakt_id`,
`title`, `year`, `watched=None`, `release_status="unknown"`, and `playable=False`.
The projection records basic identity and an optional year. Watch status and
release date remain unknown, and rows open metadata details. Reads require no
watched snapshot or source lookup.

Library reads use the existing account-generation and mutation-revision checks,
including a final check after normalization. Cache copies are invocation-memory
only, account isolated, bounded, and invalidated on guarded read failures. The
search query goes to Trakt over the existing HTTPS transport. Selected-title plugin
URLs use opaque references and a fixed mode; explicit keyboard search actions
carry no query or result in their plugin URLs. Preferences store no search history, titles,
queries or results. User-facing errors omit request URLs and private data.

## Remaining acceptance

The transport allowlist enforces the specified routes and parameters, strictly
decodes search query UTF-8, and applies existing TLS, redirect and response bounds.
After verified publication, check literal search behavior, real account API limits,
context-menu or keyboard navigation and return from details on the target TV.
Selected-title directory searches start with a saved title; the separate keyboard
search dialogs do not require list membership and cannot become widget sources.
See the [selected-title check](title-discovery.md#short-tv-check) and
[keyboard search check](title-search.md#smallest-tv-check).

## Selected-list descriptions and ratings

The Development Video selected-list request already uses `extended=full`. Its
normalized movie/show rows now retain an optional synopsis (up to 4,096 characters)
and a finite 0–10 Trakt rating with a positive integer vote count. Missing or invalid
optional fields are omitted without making a valid title unavailable. No additional
per-title request is made. Search/related routes and episode metadata are unchanged.

The existing folder/widget adapter supplies the synopsis and named `trakt` rating
to Kodi, and labels the score and vote count in the plot and movie detail dialog.
Service text cannot inject Kodi formatting. Watch state, dates, account isolation,
opaque routes and non-playable behavior are unchanged. Actual score presentation
is skin-dependent and has not been tested on TV. No IMDb or critic score is inferred
from a Trakt community rating. Artwork remains the local placeholder.

## Next metadata provider decision

Provider documentation inspected on 14 November 2026:

- [TMDB API FAQ](https://developer.themoviedb.org/docs/faq): non-commercial use is
  free with attribution; commercial use needs a licence discussion. Registration
  requires the owner to accept service terms. Its required approved logo and
  non-endorsement notice belong in an About/Credits surface before activation.
  Recommend this provider for posters/backdrops, matched by IDs rather than title
  guesses, after reviewing credential distribution and image/cache requirements.
- [IMDb non-commercial datasets](https://developer.imdb.com/non-commercial-datasets/):
  personal/non-commercial subsets include title IDs and ratings, but the listed
  datasets do not supply poster images or plot summaries. Their terms do not grant
  unrestricted redistribution. Do not scrape IMDb pages or bundle their images.
- [Rotten Tomatoes licensing](https://www.rottentomatoes.com/help_desk/licensing):
  application/API/data-feed use requires submitting the proposed use for review;
  attribution and links back are required. No approval or free licence is assumed.
- The official Trakt response contract above exposes `overview`, `rating` and
  `votes` under `full`, with images as a separate extension. An image field alone
  is not proof of entitlement or permission to reuse its upstream artwork.

No new provider credentials, network endpoints, third-party artwork or paid service
are introduced in this batch. Original source licensing does not relicense service
metadata. The owner must register/accept any new provider terms; credentials must
not be pasted into chat or committed. A build secret embedded in a public ZIP would
still be public, so it is not a credential-distribution solution.

## TMDB artwork cache candidate

Direct TMDB artwork is currently deferred by owner direction. The [bounded artwork cache](tmdb-artwork.md)
retains paths only and is not yet wired into Kodi. List normalization retains an
optional validated TMDB ID without additional reads or altering Trakt identity.
Registration/terms, credential delivery, attribution and image-retention decisions
remain activation gates. Existing synopsis and Trakt-rating display is unchanged.

The installed Helper compatibility boundary is documented in [Kodi metadata identity](kodi-metadata.md).
