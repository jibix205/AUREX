# AUREX Secret Storage

On Windows, `WindowsDPAPISecretProvider` encrypts secret values with the
current Windows user DPAPI context. Encrypted binary blobs are stored outside
configuration JSON and SQLite databases. Do not copy blobs between Windows
users or machines. Deployment validation must verify DPAPI round-trip,
credential deletion, file ACLs, and Telegram message deletion.
