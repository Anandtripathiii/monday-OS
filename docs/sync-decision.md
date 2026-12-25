# Sync Architecture Decision: Supabase vs Firebase

**Date:** 2026-12-25

## Comparison Summary

| Criterion | Supabase (Postgres + Realtime + Storage + Edge Functions) | Firebase (Firestore + Auth + FCM) |
|---|---|---|
| **Offline-first Android** | Requires local Room DB + explicit outbox/inbox sync engine (chosen anyway for E2E encryption & deterministic LWW/field merge). | Built-in Firestore disk cache, but does not natively support client-side E2E ciphertext merge with custom PC SQLite schemas. |
| **Windows Python backend** | Clean official `supabase-py` / REST + Realtime WebSocket; matches relational SQLite tables 1:1. | `firebase-admin` works on PC, but NoSQL document model diverges from PC SQLite tables. |
| **Security & RLS** | Standard SQL Row Level Security (`auth.uid() = user_id`) directly on Postgres tables. | Proprietary Firestore Security Rules. |
| **Free-tier limits** | 500 MB Postgres, 5 GB egress/mo, 50k MAUs. **Caveat:** Free projects pause after 7 days of inactivity. | 1 GiB Firestore, 50k reads / 20k writes per day; Blaze plan needed for Functions. |
| **Push wake-up** | Pair with **FCM** (Firebase Cloud Messaging) high-priority data messages to wake idle Android devices. | Native FCM. |

## Decision
- **Primary Cloud Sync:** **Supabase** (Postgres + RLS + Realtime + Storage + `connector-proxy` Edge Function), abstracted behind a `SyncBackend` interface in both Python (`services/backend`) and Kotlin (`:core-data`) so the cloud provider can be swapped without touching feature code.
- **Push Wake-Up:** **FCM** high-priority data messages only (no Firestore dependency).
- **Local-First + E2E Encryption:** Both PC (SQLite) and Android (Room) write locally first, encrypt sensitive `payload` blobs on-device with XChaCha20-Poly1305 / AES-256-GCM before upload, and sync via ordered `outbox`/`inbox` queues.
- **Caveat noted:** On Supabase Free Tier, inactive projects pause after 7 days; either keep a periodic health ping / scheduled backup or upgrade to Pro for production.
