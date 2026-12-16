# Object storage

## What object storage is

Object storage, such as Amazon S3, stores files as objects: a key, the bytes and some metadata, in a flat namespace of buckets. It scales to huge amounts of data, keeps several copies for durability, and is cheap per gigabyte, which makes it the usual place for images, videos, backups and logs.

It is not a file system or a database: objects are written whole rather than edited in place, and there is no querying beyond listing keys by prefix.

## Keeping files out of the database

Large files usually don't belong in a database. The common pattern stores the file in object storage and keeps only its key and metadata, such as owner, size and type, in the database row.

## Presigned URLs

Instead of sending uploads through the application's servers, the server can create a presigned URL: a link that grants permission to upload or download one object for a short time. The client then transfers the file directly to or from storage, which takes load off the servers.

## Large uploads

Multipart upload splits a large file into parts that are uploaded separately, in parallel, and joined at the end. A failed part can be retried on its own instead of restarting the whole upload.

## Storage classes and serving

Storage classes trade price for access: frequently used data sits in a standard class, while archives go to colder classes that cost less to store but more, or longer, to read back. Lifecycle rules move or delete objects automatically as they age. For files served to many users, a CDN in front of object storage cuts latency and cost.
