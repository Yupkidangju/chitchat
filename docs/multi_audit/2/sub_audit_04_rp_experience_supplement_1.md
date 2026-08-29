# Sub Audit Report

## 1. Audit Metadata

- Audit Turn: `2` (coverage-gap supplement `1`)
- Perspective: `A04-S1 — hostile DOM data-flow / renderer sink review`
- User Goal: Provider/Vibe/persisted/API error-controlled values must not become executable or unsafe frontend DOM; determine whether the existing RP UI renderer preserves that boundary.
- Audit Basis: Standard-backed / Goal-driven
- Standard Path: `/mnt/Projects_SSD/python/chitchat/AI_AUDIT_DOC_STANDARD.md`
- Report Contract: `/home/eunho1/.codex/skills/multi-audit/references/report-contract.md`
- Evidence date: `2026-08-29` (Asia/Seoul)
- Scope relation: Supplement to the sealed A04 RP-experience report. The original report was not read or modified.
- Method: Static taint tracing from API/provider/DB/error sources to `innerHTML`/`insertAdjacentHTML`/`textContent`, plus a clean local headless DOM smoke. No hostile payload was executed.

## 2. Assigned Scope

This supplement only examines renderer data flow for:

- Vibe persona list/result fields, with emphasis on `realism_level` and other provider-derived output.
- Provider values that can be persisted and later placed into form attributes.
- API and provider error strings, including `err.stack`/`err.message` in app initialization.
- Positive escaping controls (`escapeHtml`, `textContent`, DOM option construction) and remaining direct sinks.
- Whether the previously observed navigation accessibility gap changes the DOM-injection/security conclusion.

## 3. Excluded and Uninspected Scope

- Per instruction, no file under `docs/audit/**` or `docs/multi_audit/**` was read; no other auditor report was consulted.
- No source, test, config, product document, user DB, build artifact, or sealed report was modified.
- No hostile HTML/JS payload, form mutation, provider call, external request, cookie/storage read, or credential access was performed.
- No claim is made about exploitability through a particular browser beyond the static sink and the server CSP currently observed. The CSP is a mitigation signal, not a substitute for context-safe rendering.
- The clean browser run used a separate temporary app-data directory and only loaded the empty local app shell.

## 4. Evidence Examined

### Static sources

- `frontend/js/api.js`, `frontend/js/app.js`
- `frontend/js/pages/personas.js`, `providers.js`, `lorebooks.js`, `worldbooks.js`, `chat_profiles.js`, `chat_session.js`, `chat_composer.js`, `chat_utils.js`, `settings.js`, `prompt_order.js`
- `src/chitchat/api/app.py`, `src/chitchat/api/routes/personas.py`, `src/chitchat/api/routes/providers.py`
- `src/chitchat/domain/vibe_fill.py`
- `spec.md` §§16 and 19.2.4, `designs.md` §§14 and 18.5

### Commands and safe runtime evidence

- `rg -n 'innerHTML|insertAdjacentHTML|textContent|realism_level|err\\.stack|err\\.message|data\\.content|error|provider|Vibe' frontend/index.html frontend/js frontend/css` — enumerated renderer sinks and dynamic sources.
- `rg -n '\$\\{' frontend/js --glob '*.js'` — enumerated template interpolations for context review.
- `CHITCHAT_APP_DATA_DIR=/tmp/chitchat-a04-s1-hyOwP9 PYTHONPATH=src ./.venv/bin/uvicorn chitchat.api.app:create_app --factory --host 127.0.0.1 --port 8000 --log-level warning` — local-only app boot with no provider credentials.
- `google-chrome --headless=new --no-sandbox --disable-gpu --user-data-dir=/tmp/chitchat-a04-s1-chrome --window-size=1440,900 --virtual-time-budget=4000 --dump-dom http://127.0.0.1:8000/` — clean DOM contained the expected `v1.1.3`, chat shell, and only the static module script; no payload was supplied.
- `frontend/js/api.js:75-79` — `escapeHtml` uses a text node then serializes it, and `:108-126` writes toast messages via `textContent`.
- `src/chitchat/api/app.py:160-172` — observed CSP includes `script-src 'self'`, `object-src 'none'`, and `style-src 'self' 'unsafe-inline'`.

## 5. Findings

### [A04-S1-F001] Provider/Vibe-derived `realism_level` is interpolated into HTML without escaping

- Area: Vibe persona list/result, DOM injection, provider-output trust boundary
- Severity: Major
- Status: Confirmed
- Summary: `realism_level` originates in the VibeSmith provider JSON and is not constrained to an enum at the parser/API boundary, but is inserted directly into two `innerHTML` templates.
- Evidence:
  - `src/chitchat/domain/vibe_fill.py:60-65` describes allowed values in the LLM prompt, while `:230-246` validates only required sections and `identity.name`; it does not validate or normalize `generation_summary.realism_level`.
  - `src/chitchat/api/routes/personas.py:66-88` exposes `realism_level` as an unconstrained `str` in list and summary response models. `:174-186` copies the provider-derived value into the response.
  - `frontend/js/pages/personas.js:69-81` renders the persisted persona list and uses `${p.realism_level}` at `:80` without `escapeHtml`.
  - `frontend/js/pages/personas.js:215-227` renders the immediate Vibe result and uses `${result.realism_level}` at `:223` without `escapeHtml`.
  - The same template uses `escapeHtml` for `name`, `interpretation`, and `core_tension` at `:221-224`, demonstrating that this omission is a field-specific sink rather than a deliberate text-only renderer.
- Expected Basis: `AI_AUDIT_DOC_STANDARD.md` SEC-008 requires renderer enforcement of the DOM injection boundary. Provider/LLM output and persisted persona fields are untrusted data; all values inserted into HTML text/attributes must be escaped or rendered with `textContent`/DOM APIs.
- Actual: A provider response or persisted row containing markup in `realism_level` reaches `innerHTML` as markup. Prompt wording alone does not enforce the response and no Pydantic enum/allowlist closes the boundary.
- Impact: A hostile/misbehaving provider or tampered local row can inject arbitrary DOM into the persona list and Vibe result preview. Current CSP may block some inline script execution, but it does not make unsafe markup insertion acceptable and can still permit UI spoofing/DOM integrity loss through allowed resource contexts.
- Suggested Action: Render `realism_level` via `escapeHtml` at minimum, preferably validate against the documented enum at `parse_vibe_response` and the API response boundary. Keep the provider output as text even if the value is expected to be one of five labels.
- Re-audit Method: Use a non-executing fixture value containing `<`/`>`/quotes (do not run it as code), pass it through parser/API mock data, and assert the resulting DOM has one text node with no added elements/event attributes. Add regression coverage for both list and immediate result sinks.
- Confidence: High
- Notes: This is the principal current DOM-injection finding. The clean browser smoke only proves the empty shell, not this unexecuted hostile fixture.

### [A04-S1-F002] App initialization error detail is written to `innerHTML` without escaping

- Area: app init/render failure path, API error propagation, DOM injection
- Severity: Major
- Status: Probable
- Summary: The fallback UI for an uncaught page-render error interpolates `err.stack || err.message` directly into a `<pre>`. `api.js` constructs errors from server `detail`, so a provider/DB/API-controlled error can become part of the message used by this sink.
- Evidence:
  - `frontend/js/app.js:91-97` catches `navigateTo('chat')` failures and assigns `${err.stack || err.message}` directly to `pageContainer.innerHTML` at `:96`.
  - `frontend/js/api.js:13-19`, `:28-38`, `:44-54`, and `:60-66` use `err.detail` from non-2xx JSON responses to construct `Error` messages. Those details can contain backend/provider/DB error text.
  - Most page loaders catch their own `apiGet` failure and call `showToast`, but any uncaught render/shape exception reaches the app-level fallback. A JavaScript `Error` stack includes its message, so a message containing markup is not made safe by selecting `stack`.
  - By contrast, `frontend/js/api.js:108-126` uses `toast.textContent`, and several page-level error sinks use `escapeHtml`; the app-level fallback does not.
- Expected Basis: Error text is untrusted output. The UI may show a bounded diagnostic, but it must use `textContent`/safe DOM construction or `escapeHtml`; raw stack traces should not be inserted into HTML.
- Actual: An unhandled init/render exception can cause API/provider-controlled text to be parsed as HTML in the app shell. There is no user-visible bounded/truncated diagnostic policy on this path.
- Impact: A crafted error detail can cause markup injection during the failure path, while raw stack exposure also leaks internal implementation details. The error page is exactly the path users reach when setup/network failures occur.
- Suggested Action: Replace the template with DOM construction and `pre.textContent = sanitizedMessage`; cap displayed error length, omit stack in production, and keep full diagnostics only in a controlled log. Add a single safe error renderer used by init and page failures.
- Re-audit Method: Mock `navigateTo`/`apiGet` to throw an `Error` whose message contains inert angle-bracket test text; verify the fallback DOM contains text only, no descendant elements, and no raw stack markup. Confirm network/provider error responses follow the same renderer.
- Confidence: Medium
- Notes: The direct unsafe sink is confirmed; the provider-controlled reachability depends on an exception escaping page-level catches, so status remains Probable.

### [A04-S1-F003] Provider edit form contains latent unescaped persisted values in HTML attributes

- Area: Provider persisted data, edit modal, attribute-context escaping
- Severity: Major
- Status: Probable
- Summary: `showProviderForm(existing)` inserts persisted `existing.name` and `existing.base_url` directly into double-quoted `value` attributes. The current list has no edit CTA and the only current call passes no argument, so this is a latent reachable sink rather than a demonstrated current click path.
- Evidence:
  - `frontend/js/pages/providers.js:92-129` builds the provider modal. At `:101`, `${existing?.name || ''}` is inserted directly into `value`, and at `:117`, `${existing?.base_url || ''}` is inserted directly into `value` without `escapeHtml`.
  - `frontend/js/pages/providers.js:29-32` calls `showProviderForm()` only for the new-provider path; `rg -n 'showProviderForm' frontend/js/pages/providers.js` finds no current `showProviderForm(existing)` call. The current UI therefore does not expose the latent edit branch, but the function and API PUT path exist.
  - `src/chitchat/api/routes/providers.py:27-33` accepts user/persisted `name` and `base_url`; `:112-146` exposes update. These are not compile-time constants.
  - Other provider display fields use `escapeHtml` at `providers.js:70`, but the edit attributes do not.
- Expected Basis: SEC-008/context-aware encoding requires attribute values to be escaped or assigned with DOM properties. Persisted local values are still untrusted for renderer integrity.
- Actual: If the existing-provider edit path is wired or invoked, a quote/markup in name/base URL can break out of the value attribute and inject markup. The current absence of an edit CTA reduces present reachability but does not make the sink safe.
- Impact: Future provider repair/edit UX could introduce stored XSS or UI spoofing at the point where users handle provider configuration.
- Suggested Action: Set `input.value` through DOM APIs after constructing the modal, or apply `escapeHtml` for every attribute-context insertion. Add a static rule/test forbidding unescaped dynamic interpolation in HTML attributes.
- Re-audit Method: Wire only a test/mock invocation of `showProviderForm(existing)` with inert special characters and assert attribute/value round-trip without new DOM nodes; then verify the actual edit CTA once implemented.
- Confidence: Medium
- Notes: This supplement does not classify canonical generated IDs in `data-*` attributes as hostile arbitrary strings; those IDs are server-generated. Attribute sinks should still be migrated to DOM property assignment for defense in depth.

### [A04-S1-F004] Escaping coverage is otherwise consistently applied to the inspected Vibe/chat data sinks

- Area: positive control, renderer safety coverage
- Severity: Info
- Status: Confirmed
- Summary: The taint pass found several correct controls; they reduce the conclusion to field/path-specific findings rather than a blanket claim that every `innerHTML` use is unsafe.
- Evidence:
  - `frontend/js/api.js:75-79` implements `escapeHtml` by assigning the source to a text node before serializing it.
  - Persona `name`, `age`, `gender`, `occupation`, `core_tension`, `interpretation`, editor JSON/fields are escaped in `frontend/js/pages/personas.js:72-76`, `:221-224`, `:286-314`, and `:403-431`.
  - Lore/World titles, keys, contents, book names, and generated previews are escaped in `frontend/js/pages/lorebooks.js:67-69`, `:140-157`, `:221-229`, `:391-393` and `frontend/js/pages/worldbooks.js:67-69`, `:140-157`, `:218-222`, `:441-442`.
  - Chat message/error content uses `escapeHtml` or `textContent` in `frontend/js/pages/chat_utils.js:22-40` and `frontend/js/pages/chat_composer.js:58`, `:100`, `:104`, `:134`, `:228`, `:278`, `:340-375`, `:470-539`.
  - External model option labels/values use DOM properties in `frontend/js/api.js:81-98`; toast messages use `textContent` at `:119-126`.
- Expected Basis: Context-aware output encoding should be applied at every user/provider/DB-controlled sink.
- Actual: The inspected positive paths are text-safe; F001–F003 are exceptions requiring targeted fixes. Static constants such as `WORLD_CATEGORIES` labels/descriptions and internal route keys are not provider-controlled in the inspected paths.
- Impact: No additional broad renderer finding is raised from these paths. This does not waive the named unescaped sinks or future dynamic template additions.
- Suggested Action: Preserve these controls, add a lint/test inventory for every dynamic `innerHTML` interpolation, and prefer DOM APIs where data is placed in attributes/styles.
- Re-audit Method: Run a source sink inventory plus inert special-character fixtures for each dynamic field; verify no new element/attribute is created and that CSP remains defense in depth.
- Confidence: High

## 6. Uncertainties and Clarifications Needed

- No hostile payload was executed, by instruction. F001–F003 are based on source-level taint and context analysis; F001 is currently reachable in persona list/result rendering, F002 depends on an uncaught init/render error, and F003 depends on the latent provider edit branch being wired.
- `src/chitchat/api/app.py:165-168` CSP (`script-src 'self'`, `object-src 'none'`, restricted `connect-src`) may block some exploit techniques. It does not turn unescaped HTML into a safe sink and does not address markup/UI spoofing or future policy changes.
- The prior navigation accessibility observation (semantic `<li>`/`<div>` click targets without keyboard roles) does not change the DOM-injection conclusion: it is a separate usability/accessibility defect, neither a mitigation nor additional evidence of XSS. It may reduce reachability for keyboard users but does not reduce risk for mouse/API/error paths.
- Browser DevTools MCP was unavailable; the clean native headless DOM run did not exercise Vibe/provider/error states. No cookies, storage, or credentials were read.

## 7. Perspective Decision

**Decision: HOLD for the renderer security boundary until F001 and F002 are fixed; track F003 before exposing provider edit.**

The renderer is not broadly unsafe: most inspected data paths use `escapeHtml` or `textContent`, and a clean empty app shell loaded without payloads. However, the current unescaped provider-derived Vibe `realism_level` sinks are directly reachable, and the app-level raw error fallback is an unsafe failure-path sink. Navigation accessibility does not alter that security decision. A security/DOM PASS should require context-safe output at every dynamic text/attribute sink plus deterministic inert-character regression fixtures.
