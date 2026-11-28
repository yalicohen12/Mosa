# Mosa – Documentation Index

Personal stock valuation tool (Alpha Spread-style) for US large/mid caps, with user-adjustable assumptions and Monte Carlo analysis.

| Folder | Contents |
|---|---|
| [goal/](goal/) | What we build and what we don't: [vision](goal/vision.md), [scope](goal/scope.md) |
| [architecture/](architecture/) | How it fits together: [overview](architecture/overview.md), [data layer](architecture/data-layer.md), [engine](architecture/engine.md), [API](architecture/api.md), [frontend](architecture/frontend.md), [decisions](architecture/decisions.md) |
| [models/](models/) | Valuation methodology: [FCFF DCF](models/dcf-fcff.md), [residual income](models/residual-income.md), [relative valuation](models/relative-valuation.md), [Monte Carlo](models/monte-carlo.md), [default assumptions](models/default-assumptions.md) |
| [data/](data/) | [sources & gaps](data/sources.md), [XBRL tag mapping](data/tag-mapping.md) |
| [plans/](plans/) | Forward plans: [master plan](plans/00-master-plan.md), product, market, business, architecture, design, motion, web platform, engine review, bug bash, features |
| [validation/](validation/) | [universe harness](validation/README.md): failure-mode and sector-bias reports over a frozen ticker universe |
| [roadmap/](roadmap/) | [phases and to-dos](roadmap/todo.md) (historical, superseded by GitHub issues), [UI/UX review](roadmap/ui-ux-review.md) (plans vs current web app, prioritised backlog) |

Start with `goal/vision.md`, then `architecture/overview.md`, then `plans/00-master-plan.md`. Work is tracked in [GitHub issues](https://github.com/yalicohen12/Mosa/issues), not in Markdown.
