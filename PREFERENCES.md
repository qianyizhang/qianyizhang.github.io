# Portfolio preferences

Editorial, copy, and layout preferences for `qianyizhang.github.io` and all linked project landing pages.

## 1. Provenance & hierarchy

- **Separate original work from remixes.** When a page holds both original ideas and studies/remixes of others’ work, split them into explicit groups and make original work visually primary (larger scale, stronger framing, top placement).
- **Keep group labels terse.** Prefer plain labels like `Original` / `Remixes` (`原创` / `改编`) over padded titles.
- **Give each group a one-sentence description.** State plainly what the group is and why it exists.
- **Credit inspirations honestly.** On remix or study pages, acknowledge the source clearly without pretending it is original or hiding original work beside it.

## 2. Bilingual copy (EN & ZH)

- **Write Chinese natively, not as literal translations.** Avoid translationese structures like `追踪寻找……之路` or stiff calques like `研究展示` for *Showcase*.
- **Keep clean English concept phrases as-is when translation feels forced.** Simple, clear English phrases like *A personal context layer* can stay in English in Chinese mode rather than forcing an awkward literal equivalent.
- **Cut buzzwords and stacked noun phrases.** Avoid corporate jargon (`沉淀`, `赋能`, `打造`) and heavy prepositional noun stacks (`在本地个人上下文层中`).
- **Keep titles and summaries crisp.** Aim for short, speakable titles (1 line on desktop) and one concrete sentence describing what the visitor can do or see.
- **Keep index and site titles aligned.** A project’s card title on `index.html` should match its landing page title in both English and Chinese.

## 3. Visual restraint & chrome

- **Let the work carry the page.** Establish hierarchy through scale, proportion, typography, and hairline rules rather than heavy shadows, badges, or marketing copy.
- **Keep portfolio chrome quiet and consistent.** Provide unobtrusive `← Projects`, `GitHub ↗`, and `中文` / `EN` controls; keep internal prototypes or dev tools out of primary top navigation.
- **Share language state across the origin.** All sites live under `https://qianyizhang.github.io/` — standardize on EN default, `?lang=zh` override, shared `localStorage` key `lang`, and `html[lang="zh-Hans"]` so toggling language on the index carries into every project.
- **Support clean responsiveness and accessibility.** Zero horizontal overflow on desktop and mobile (`1280×900`, `390×844`) in both languages, clear keyboard focus, and light/dark scheme support where the site aesthetic allows.
