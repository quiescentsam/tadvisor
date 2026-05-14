# Glossary

Short definitions of financial terms used in TAdvisor docs and code. Each term has a stable anchor you can link to as `glossary.md#slug`.

| Term | Summary |
|------|---------|
| [Equity](#equity) | Ownership stake in a firm, or total account value (cash + positions). |

---

## Equity

**Equity** has two common meanings in markets:

1. **Equity securities (stocks)** — A share of **ownership** in a company. Holders have a residual claim on the firm’s assets and earnings after debts and other obligations. “Going long equity” usually means buying shares (or funds that hold them).

2. **Account or portfolio equity** — The **total economic value** of a trading account at a point in time. Practically, it is **cash plus the mark-to-market value of open positions** (and for margin accounts, minus amounts borrowed). Brokers often show this as *net liquidation value* or *equity with loan value*. It is the base many systems use for **risk and position sizing** (e.g. “risk 1% of equity per trade”).

In TAdvisor, fields like `equity` on `PortfolioRequest` / `PortfolioState` follow the **account-equity** meaning: a dollar figure representing overall portfolio value passed into the agent pipeline alongside cash, positions, and limits—not the word “stock” by itself.

---

*This glossary is for education only; nothing here is investment advice.*
