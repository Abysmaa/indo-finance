# Sources, attribution and rights

| Input | Provider / role | Limitations and permissions |
|---|---|---|
| Bank adjusted closes, IHSG, GC=F | [Aethereal datasets](https://dataset.aethereal.top), public Yahoo-derived CSV archives; direct Yahoo fallback | Daily archives may lag or use ambiguous futures date labels. Public access does not establish redistribution rights. Research/educational use only pending owner rights review; do not commit/rehost raw CSV. |
| USD/IDR | [Frankfurter](https://frankfurter.dev/v1/), ECB reference | Reference daily rate, not an executable FX quote. Carry date/status kept separately; no future FX or >7-day carry used. |
| Latest IDX quote | Community IDX REST wrapper, Yahoo-derived; direct/cache fallback | Not an exchange-licensed real-time feed. Provider timestamp separate from fetch time; delay unverified. Request errors and daily fallback remain visible. |
| Headlines | [Google News RSS](https://news.google.com/rss), Indonesian queries | Original publishers retain rights. Store locally for analysis; avoid redistributing restricted headlines/articles. URLs/publication/source/first availability and model version remain local. RSS history is incomplete. |
| Demonstration | Repository-authored seeded synthetic prices/headlines | No external market data or human annotations; exported artifacts explicitly labeled SYNTHETIC DEMO. |

Network ingestion is optional and bounded by provider timeouts, retries and archive size limits. No provider success is inferred from a working demo. API credentials and private caches must stay outside Git. The repository does not grant rights to third-party data or models. Optional classifier license/revision and financial-domain evaluation are unverified; no weights are redistributed. No software license has been invented for the owner: choose/approve a project license before a public release.

Gold RSS queries now target world gold/futures context. Legacy locally cached Antam headlines may describe retail physical gold and must not be treated as instrument-specific futures evidence; model versions and article sources remain visible.
