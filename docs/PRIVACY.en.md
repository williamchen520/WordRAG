# Privacy Policy · Vocabulary Agent

**Effective date:** 2026-10-21 · **Last updated:** 2026-10-21 · **Applies to:** V11.91 and later
**Scope:** the Windows desktop app — the Microsoft Store version and builds made from the
open-source repository behave identically.

> Chinese version: [`PRIVACY.md`](PRIVACY.md). If the two ever differ, the Chinese version governs.

---

## In one sentence

**This app does not collect, upload, or store any personally identifiable information.**
Lookups, etymology, word families, collocations, your vocabulary notebook and review schedule
all run locally on your PC. **The developer operates no server**, so there is no path by which
your data could reach us. The only network activity happens when **you** enable "Online AI" and
supply your own API key — and then the request goes **from your PC straight to the provider you
configured**. We do not proxy it, and we cannot see it.

---

## 1. What we do not collect

| We do not | Detail |
|---|---|
| Require an account | No sign-in, no user ID, no email verification |
| Collect usage analytics or telemetry | No tracking events, no "anonymous usage data" option |
| Embed advertising or analytics SDKs | No third-party analytics, ads, or push components |
| Upload crash logs | Crash logs are written to your machine only (§3); we see them only if you copy them to us |
| Fingerprint your device | The self-check reads total RAM and OS version and prints them **to the local log only** |
| Touch unrelated files | The app accesses only its own lexicon and config directories |

---

## 2. What works fully offline

These features make **no network request at all** and work with the network cable unplugged:

- Word lookup and definitions, examples, etymology chains
- Morpheme breakdown (prefix / root / suffix)
- Word families, degree scales, semantic relations and the vocabulary graph
- Corpus examples and collocations
- Vocabulary notebook, daily plan, review, quizzes, cloze tests, export
- Pronunciation (uses the operating system voice engine; no audio is downloaded)

---

## 3. Local data: what is stored, where, and what happens if you delete it

All writable data lives in your user profile:

```
%LOCALAPPDATA%\EtymologyRAG\
```

> We deliberately do **not** use `%APPDATA%` (roaming). Roaming is synchronised across domain
> accounts, and a multi-gigabyte lexicon plus logs should not be synced; hence all writable
> data goes to `%LOCALAPPDATA%`.

| File / folder | Contents | Purpose | If deleted |
|---|---|---|---|
| `data\` (inside the install folder in the Store version) | 9 read-only databases, 4.57 GB | Lookup data | Lookups fail; reinstall restores it |
| `vocab_user.db` | Your notebook, review history, study stats | Review and quizzes | Notebook is emptied |
| `translation_tm.db` | Translation memory of definitions you looked up | Consistency and speed | Regenerated on demand |
| `ai.json` | AI mode, your base URL / model name / **API key** | Online AI settings | Re-enter settings and key |
| `consent.json` | Which version of the disclaimer you accepted, and when | First-run agreement | The disclaimer is shown again |
| `logs\console.log`, `logs\crash.log` | Runtime log and crash stack (contains local paths and version) | Troubleshooting | Lose diagnostic detail; app still works |

**About the API key in `ai.json` (stated plainly):**

- It is written to disk **only when you click Save** in AI Settings (the UI says so explicitly).
- It is stored as **plain text JSON, with no additional encryption** — protection relies on
  Windows account permissions (by default only your account can read that folder).
- "Clear API key" removes the `api_key` field and switches the mode back to "Auto (local first)".
  Note that it does **not** clear the base URL or model name (those are kept by design); to be sure
  nothing online is used, also select "No AI".
- You may skip the UI entirely: supply the key via an environment variable or a command-line
  argument, in which case it is only held in memory.

**Uninstall:** the Microsoft Store (MSIX) version removes this folder together with the package.
The installer / open-source builds leave your notebook in place; delete the folder yourself.

---

## 4. Online AI: the only feature that uses the network

### 4.1 When it connects

The default mode is **"No AI"**. With no key and no mode change, the app makes no outbound
request. It connects only after **you** select "Online AI" (or "Auto" with online configured).

### 4.2 What is sent, and to whom

- **To whom:** the **base URL you entered** (for example an OpenAI-compatible endpoint under
  your own account). No third-party endpoint is hard-coded anywhere in the app.
- **What:** the word or text you are looking up, the structured entry for that word
  (definitions, etymology, morphology, word family — needed for the model to analyse), and
  request parameters such as model name and temperature.
- **What is not sent:** your Windows user name, local paths, notebook contents, logs,
  `consent.json`, or any other machine-identifying information.

### 4.3 We are not in the middle

The request travels **directly from your PC to your provider**. There is no relay server and no
proxy. The developer cannot intercept, inspect, or retain your queries, your key, or the
responses.

### 4.4 Third parties and cost

Your query reaches that provider, and **how it logs, retains or uses it is governed by that
provider's privacy policy**, which is outside the scope of this document. Please read their terms
before choosing one. Obtaining the key and **all associated fees are your responsibility**; this
app provides **no default key**, no top-up, and no payment on your behalf.

### 4.5 Local AI stays local

"Local AI" connects to Ollama on your own machine (default `http://127.0.0.1:11434`). Nothing
leaves the computer and no external server is involved.

---

## 5. Complete list of network activity

| Scenario | Destination | Purpose | Can it be turned off? |
|---|---|---|---|
| Opening the UI | `http://127.0.0.1:5099` (5100–5199 if busy) | The app's own local web UI | No — this is the app itself |
| Online AI query | **The base URL you configured** | Model-generated analysis | Yes — switch to "No AI" |
| Local AI query | `http://127.0.0.1:11434` (your Ollama) | Local model analysis | Yes — switch to "No AI" |
| App updates (Store version only) | Microsoft Store | Delivering updates | Controlled by Windows settings |

**There are no other outbound connections**: no phone-home at startup, no lexicon downloads, no
ad requests.

---

## 6. The local service listens on loopback only

The UI is served by a local process that binds to `127.0.0.1` exclusively:

- It is **not reachable from the local network**; other devices on the same Wi-Fi cannot connect.
- Consequently it does not trigger a Windows Firewall prompt.
- It picks the first free port starting at 5099 and will not squat on another program's port.

---

## 7. Microsoft Store

If you buy or install through the Microsoft Store, **purchases, payment, installation, updates
and crash reports** are handled by Microsoft and covered by the
[Microsoft Privacy Statement](https://privacy.microsoft.com/). We do not receive your name,
email address, payment details, or device inventory from Microsoft.

---

## 8. Children's privacy

The app is not directed at children under 13 and **collects no personal information from anyone**,
children included. With no account and no upload channel, there is no path for children's data to
be collected.

---

## 9. Data security

- **No server means no server-side breach**: your queries, notebook and key are never in our hands.
- The security of local data depends on your Windows account and disk encryption (BitLocker is
  recommended).
- The key in `ai.json` is stored in plain text (§3). On a shared PC, prefer not saving the key, or
  clear it after use.

---

## 10. Your rights

- **Access:** everything listed in §3 is ordinary files (JSON / SQLite) that you can open yourself.
- **Deletion:** delete `%LOCALAPPDATA%\EtymologyRAG\`; the app recreates what it needs next launch.
  Uninstalling has the same effect.
- **Export:** the notebook supports export (including Anki); the review database can be backed up
  by copying the folder.
- **Withdrawal of consent:** no request needed — there is no account, and therefore no
  account-deletion process.

---

## 11. Open source and third-party data

- The app is released under **AGPL-3.0-or-later**, so the behaviour described here can be verified
  line by line (privacy-relevant code: `web_service/paths.py`, `web_service/ai/config.py`,
  `web_service/crashlog.py`, `web_service/consent.py`).
- Lexicon content is derived from public sources including ECDICT, Open English WordNet, CMUdict,
  wordfreq, SentiWordNet, Tatoeba and the Brown / OANC corpora, each under its original licence.
  These are baked into the lexicon **at build time**; nothing is fetched at runtime.

---

## 12. Changes to this policy

- Any change updates the "Last updated" date above. A material change affecting your rights
  (for example, introducing any form of data collection) would be announced in a dialog at
  startup and would take effect only after you agree.
- As of this version the app performs **no data collection of any kind**, so there is no existing
  data that could be repurposed.

---

## 13. Contact

- Questions and privacy requests: open an issue in the repository
  (`https://gitee.com/williamsucas/etymology-rag/issues`)
- Email: `<your contact address here>` — **must be a real, monitored address before Store
  submission**; review checks it.

---

*Guiding principle: this policy states **only what the code actually does**. Every "we do not
collect" claim above can be verified in the open-source repository.*
