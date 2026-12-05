# UnfoldLocale v1

The isolated [resolver](../../unfold_locale.py) returns the immutable string `ru` or `en` from caller-supplied display-language signals. It follows the approved [product precedence](../strategy/v2/PRODUCT.md) and [Web discovery rules](../strategy/v2/DISCOVERY.md). [Scope in #278](https://github.com/Dimash313/FileShape/issues/278)

| Priority | Signal | Behavior |
| --- | --- | --- |
| 1 | Explicit route | Pass the locale segment as an exact lowercase `ru` or `en` string. It governs that visit, including when a manual or saved preference differs. It causes no preference write. `None` means no route signal. A supplied empty, unsupported or malformed segment raises `UnsupportedLocaleRoute`, even with valid lower-priority inputs. |
| 2 | Explicit manual choice | Used outside an explicit locale route. An exact canonical choice overrides the saved preference and platform language. Missing or invalid choices are ignored by resolution. A future UI owns preference validation, saving and deliberate navigation. |
| 3 | Saved preference | Accepts the same exact canonical strings. Absent, malformed and unsupported saved entries are ignored. |
| 4 | Platform language | Accepts one exact string with two ASCII letters, optionally followed by an ASCII hyphen and either two ASCII letters or three ASCII digits. The maximum length is six. Normalize the primary language to lowercase and discard the suffix. Only `ru` and `en` resolve. |
| 5 | Default | `en` when no supported signal applies. |

For example, `ru-RU`, `RU-kz` and `en-US` are platform language tags. Underscores, whitespace, Unicode lookalikes, scripts, variants, and lists such as an HTTP Accept-Language header are outside this input format. Platform tags cannot create public route aliases. A future router must handle unsupported locale segments before assigning SEO metadata or publishing a successful localized page. This package defines no HTTP status, redirect or URL.

The language result carries no region, identity, eligibility, rights or price. The caller supplies the platform signal and any existing preference. Resolution reads no environment, storage or network and writes no data. V1 keeps its current behavior on Bot and Mini App. Public Web routing, translations, preference storage, language controls and runtime adoption are separate work. Additional two-letter languages require updating the canonical type and allowlist, testing coverage parity and obtaining the applicable release approvals. [Migration scope](../strategy/v2/MIGRATION.md#migration-and-implementation-roadmap) · [Contract tests](../../tests/test_unfold_locale.py)
