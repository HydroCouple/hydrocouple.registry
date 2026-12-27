# The index signing key

The nightly job signs `index.json` and publishes the signature beside it as
`index.json.sig`. SWMMVis carries the public key and keeps a catalogue only when its
signature holds, so a catalogue that was changed on the way, or served by someone else at
the same address, is refused.

- **Algorithm:** Ed25519. The signature covers the exact bytes of `index.json`.
- **Public key:** `keys/index-signing.pub` in this folder, once the key exists.
- **Private key:** the repository secret `INDEX_SIGNING_KEY`, and a copy its holder keeps
  offline. It is never committed, pasted into an issue or a chat, or handed to a tool other
  than `openssl` and `gh`.
- **Until the key exists** the index is published without a signature, and SWMMVis lists
  the catalogue but installs nothing from it.

## Making the key (once, by the key holder)

Run these on your own computer, in a folder that is not a repository:

```sh
openssl genpkey -algorithm ed25519 -out index-signing.pem
openssl pkey -in index-signing.pem -pubout -out index-signing.pub
```

Then, in this order:

1. Add `index-signing.pub` to this folder through a pull request, and merge it. The job
   checks every signature against this file, so it has to be here before the job signs.
2. Give the job the private key:

   ```sh
   gh secret set INDEX_SIGNING_KEY --repo HydroCouple/hydrocouple.registry < index-signing.pem
   ```

3. Move `index-signing.pem` to offline storage and delete it from the computer.
4. Give the key's identifier and its 32 public bytes to the SWMMVis maintainers, who build
   them into SWMMVis:

   ```sh
   python tools/sign_index.py key-id --public-key keys/index-signing.pub
   openssl pkey -pubin -in keys/index-signing.pub -outform DER | tail -c 32 | xxd -p -c 32
   ```

## Checking a published index yourself

```sh
curl -sO https://registry.hydrocouple.org/index.json
curl -sO https://registry.hydrocouple.org/index.json.sig
python tools/sign_index.py verify --index index.json --signature index.json.sig --public-key keys/index-signing.pub
```

## Replacing the key

SWMMVis accepts a list of keys. A new key is first built into a SWMMVis release beside the
old one; the registry starts signing with it only after that release has been out long
enough for people to update. If the private key is lost or exposed, tell the maintainers
privately, as [SECURITY.md](../SECURITY.md) describes.
