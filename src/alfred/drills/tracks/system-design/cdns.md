# Content delivery networks

## What a CDN does

A content delivery network (CDN) is a set of servers spread across many locations that cache content close to users. A user in Tokyo gets files from a nearby CDN server instead of the origin server in Virginia, which cuts latency, because the distance data travels sets a floor on how fast a request can be.

A CDN also takes load off the origin: most requests for popular files are served from its caches and never reach the origin.

## What to put on a CDN

CDNs suit static content that many users request: images, video, JavaScript, CSS and downloads. Dynamic, per-user responses, such as a user's inbox, usually can't be cached, though a CDN can still speed them up by keeping connections to the origin open and routing over fast networks.

## Cache control

The origin controls caching with HTTP headers. Cache-Control: max-age=3600 lets the CDN and browsers keep a copy for an hour; private or no-store keeps personal responses out of shared caches.

For files that never change, a common pattern puts a hash of the content in the file name, such as app.3f9a1c.js, and caches it for a year. A new version gets a new name, so there is never a stale copy to clear.

## Invalidation

When content at the same URL changes before it expires, the CDN must be told to purge its copies. Purging takes time to reach every location and is often rate-limited, so designs prefer new file names over frequent purges.

## Push and pull

In a pull CDN, the first request for a file at a location fetches it from the origin and caches it; later requests are served from the cache. In a push CDN, files are uploaded to the CDN ahead of time. Pull is simpler and suits most sites; push suits large files known in advance, such as a video release.
