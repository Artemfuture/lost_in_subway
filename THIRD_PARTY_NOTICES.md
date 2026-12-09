# Third-party components

Dependencies and adapted templates retain their respective licenses and copyright notices.

## Astryx templates and UI

Passenger/staff layout frames were adapted from templates distributed with `@astryxdesign/core` 0.7.12. Upstream: [meta/astryx](https://github.com/meta/astryx), MIT license.

Copyright (c) Meta Platforms, Inc. and affiliates.

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

## Embeddings

[intfloat/multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small), MIT license as declared in the model card. Model weights are downloaded into an excluded Docker volume and are not committed here. Revision is pinned in the deployment configuration.

## Station directory

[HH public API, Moscow metro directory](https://api.hh.ru/metro/1), retrieved 2026-12-09. This snapshot is identified as a demonstration directory, not an authoritative current inventory from the transport operator. Synthetic items/control information were created for this demo; the directory contains no passenger records.
