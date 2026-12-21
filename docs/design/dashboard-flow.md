> Epic: #33 · Stories: #34, #35, #36

# Dashboard page flow

The figure below shows how a SonarX client moves between the dashboard pages. Each page is designed to answer the questions listed in docs/specs/dashboard-questions.md.

![Page flow diagram with two pages. A client opens the leaderboard, clicks a trader to reach the wallet lookup page, or enters a wallet address to reach it directly, and can return to the leaderboard.](dashboard-flow.png)

*Figure 1 — Page flow. How does a client get from the top traders to the details of one wallet? Source: `dashboard-flow.mmd`.*

The dashboard gives clients two ways to get started, and both lead to the wallet lookup page. When opening the dashboard, clients can either start on the leaderboard or enter a wallet address directly. On the leaderboard, they can browse the top traders, switch between time windows, apply filters and sort the results without leaving the page. Clicking on a trader takes them to that wallet's lookup page, while entering an address takes them to the same place. The wallet lookup page gives clients more information about a wallet, including its open and closed positions, realized and unrealized PNL, and trading behavior. From there, they can return to the leaderboard and continue looking at other traders. This keeps the dashboard easy to navigate while allowing clients to either discover top traders or look up a specific wallet. (#97)

## Pages and the questions they answer

| Page | Story | Questions answered |
|------|-------|--------------------|
| Leaderboard | #35 | Q1, Q5 |
| Wallet lookup | #36 | Q4, Q6, Q7 |
