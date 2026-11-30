# Fixture: must pass CKV_CUMPLO_1.
# Covers every branch of the check: digest-pinned pull, --platform prefix,
# scratch, and a stage alias referenced by a later FROM.
FROM --platform=$BUILDPLATFORM golang:1.27-alpine@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa AS build
RUN CGO_ENABLED=0 go build -o /app ./cmd/server

FROM alpine:3.20@sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb
COPY --from=build /app /app
ENTRYPOINT ["/app"]

FROM scratch
COPY --from=build /app /app
