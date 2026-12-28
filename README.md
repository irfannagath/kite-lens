# Kite Lens

Find out how much of your gain comes from one investment, which holdings offset each other and how changes in prices and quantities affected your balance. Kite Lens combines your listed holdings and mutual funds in one review.

Kite Lens runs on your computer and opens in your browser. It reads your holdings through Zerodha’s Kite CLI, the command-line tool that handles your login. **Kite Lens can’t place orders or change your investments.**

## Before you start

You’ll need a Zerodha account, an internet connection and [Python 3.11 or newer](https://www.python.org/downloads/). The launcher sets up the other software for you.

If you downloaded Kite Lens as a ZIP file, extract it first. Open the folder containing `start.bat` and `start.sh`. Choose a private location because the app saves your portfolio data there.

## Open Kite Lens

### Windows (64-bit x64)

1. Double-click **`start.bat`**. If Windows hides file extensions, look for **start** with the file type **Windows Batch File**.
2. Leave the terminal window open. The first launch can take a few minutes while it downloads and installs packages.
3. Follow the [sign-in steps](#sign-in-and-view-your-portfolio) below.

### macOS or Linux (Intel/AMD 64-bit or ARM64)

1. Open Terminal. Type `cd` followed by a space, drag the extracted Kite Lens folder into the window and press Enter.
2. Run the following command and leave Terminal open.

   ```sh
   ./start.sh
   ```

   If you see “Permission denied”, run `sh start.sh` instead.

### Sign in and view your portfolio

1. If Kite asks you to sign in, follow its prompts. Kite CLI handles your password and two-factor authentication.
2. Your browser opens **Overview** automatically. If it doesn’t, copy the full address starting with `http://127.0.0.1:` from the terminal into your browser. This address points to your own computer.
3. Check **Last successful sync** to see when the figures were fetched. Times use Indian Standard Time (IST).

**To stop**, press **Ctrl+C** in the terminal. Closing the browser tab alone leaves the app running. To use Kite Lens again, run the same launcher.

## Start with a portfolio review

**Overview** shows how many investments are above cost and how much of your gross gains comes from the largest winner. For example, two gains of ₹800 and ₹200 alongside a ₹600 loss give a net gain of ₹400. The biggest winner contributed 80% of gross gains. The other holdings together lost ₹400.

In **Holdings value change**, choose **7**, **30**, or **90 days**. The window ends on your latest saved IST day and starts at the earliest saved day within the window. The panel shows both dates and the actual number of calendar days compared, which may be shorter than the selection. There is no comparison if the window contains only one saved day or either snapshot has missing prices.

The difference is split into price changes and changes in units held. For example, if two shares worth ₹100 each rose to ₹110 and you added one share, your holdings value went from ₹200 to ₹330: ₹20 from prices and ₹110 from the extra share. Added holdings use their latest value; removed holdings use their previous value. This is not a return or a measure of profit.

**Holdings → Portfolio impact** puts the largest rupee gains and losses first. The table combines folios of the same instrument and uses holdings with both cost and price.

- **Impact** tells you how much each investment contributed to the combined open return. A ₹500 gain on a portfolio with ₹10,000 of matched cost adds 5 percentage points (pp), regardless of that holding’s individual return.
- **Weight shift** shows how far the current share of value differs from the share of cost. A position with 10% of cost and 14% of value has shifted by +4 pp.
- **Position details** shows each individual row, including rows missing a cost or price. Select a row to expand it, or focus its name and press Enter.

### How dependent are you on a few winners?

**Dependence on winners** shows what your open return would be without your three largest winners, or all winners if you have fewer. It removes both their gain and their cost. The section also shows what share of invested capital generated at least 80% of gross gains. **Losses as a share of gains** compares losses with gains. In the ₹1,000 gross gain example above, ₹600 of losses absorbed 60%.

### Explore risk

Open **Risk** for a breakdown of exposure by investment. **Effective holdings** compares your allocation with equal-sized positions. Two equal investments count as two effective holdings. A 90/10 split counts as about 1.22. Each fund counts as one instrument, so this cannot tell you which companies different funds hold in common.

Select **Load price history** to analyse eligible listed holdings. You can stop after the current instrument and resume later that day. If a download fails, check the reason next to the instrument and select **Retry missing**. Completed downloads stay in the daily cache shared with Holdings. Risk also works with Holdings charts turned off.

- **Correlation** shows how closely daily price changes moved together. Choose an instrument under **Compare** to rank the others from highest to lowest correlation. Choose **All holdings** to return to the matrix. The arrows move through groups of 12 columns. Values range from −1 to +1. A dash indicates insufficient variation.
- **Risk contribution** compares each investment’s share of combined price volatility with its share of current value. A negative contribution means it offset some of the other fluctuations.
- **Downside deviation** measures the size and frequency of negative daily price moves.
- **Diversification benefit** compares combined volatility with the weighted average individual volatility. If those are 1.5% and 2% per day, the reduction is 0.5 percentage points, or 25%.

Check the **coverage** before interpreting a result. This analysis uses current weights, a 90-calendar-day price window and at least 20 shared daily returns. It skips today’s candle, mutual funds, missing histories and unusable prices. Corporate actions can distort price changes. These estimates describe the covered holdings at their current weights, independent of when you bought them.

The [calculation rules](plan.md#3-risk) explain the assumptions. Method references include [Palomar on volatility contributions](https://bookdown.org/palomar/portfoliooptimizationbook/11.3-risk-contributions.html), [PerformanceAnalytics on downside deviation](https://cran.rstudio.org/web/packages/PerformanceAnalytics/PerformanceAnalytics.pdf#page=103) and [Choueifaty et al. on diversification ratios](https://www.tobam.fr/wp-content/uploads/2021/12/2013-choueifatyfroidurereynier-properties-of-the-most-diversified-portfolio-jis.pdf#page=3).

## Make it yours

Open **Settings**, choose a starting layout and select **Save changes**. **Review** includes the comparisons above and a breakdown of concentration. **Deep dive** turns on every section. You can switch individual sections on or off in either layout. Changing presets resets your section choices. Select **Reset to defaults**, then **Save changes** to restore Review, system theme, visible amounts and sync on launch.

| Optional section | How to read it |
| --- | --- |
| Balance history | Compare value and open cost on saved days. Incomplete totals appear as gaps. The chart needs two days and visible amounts. |
| Previous close | See how much listed prices changed at today’s quantities. This excludes funds and can differ from trading results. |
| Price history | Expand a listed investment to request up to 90 calendar days of daily closes from Kite. The chart measures the instrument independently of when you bought it. Maximum drawdown is the largest fall from an earlier peak. At least two valid closes are required. |

Settings are saved separately for each account. Turn off **Sync holdings on launch** to open your saved snapshot after Kite verifies your identity. **Refresh** still works whenever you need it.

## Find your way around

| What you want to do | Where to look |
| --- | --- |
| See your total value, cost and gain or loss | **Overview** also shows your split between listed holdings and mutual funds, plus your five largest investments. |
| Find an investment | Open **Holdings** and search by name, symbol or ISIN (the investment’s identification code). Use **Listed** or **Mutual funds** to narrow the list. |
| Sort your investments | Select a column heading or use **Sort by** on smaller screens. **Reset sort** keeps your filters and restores the largest gains or losses first in Portfolio impact and the largest values first in Position details. |
| Check what you paid | Select a holding’s name to see its open cost, exchange or mutual fund NAV date when available. NAV is the price of one fund unit. |
| Get updated figures | Select **Refresh** to fetch data from Kite. Reloading the browser tab shows the last saved figures. |
| Hide rupee amounts | Select **Hide amounts**. Names, quantities, weights and percentage changes remain visible. The choice persists across launches. |

Search and sorting work locally. Search text and the holding type filter carry over when you switch between Portfolio impact and Position details. Expanding a listed row only calls Kite when price history is enabled and the daily cache is empty. Refreshing or changing pages resets table controls. Choose system, light or dark in Settings.

## Understand the numbers

Suppose you still own two shares that cost ₹100 each. The latest price is ₹120 per share.

| Figure | What it means | Example |
| --- | --- | ---: |
| Open cost | What you paid for the shares you still hold | ₹200 |
| Holdings value | What those shares are worth at the latest price | ₹240 |
| Unrealised gain or loss | Current value minus open cost, before you sell | +₹40 |
| Return | Unrealised gain or loss divided by open cost | +20% |
| Weight | Share of the full priced portfolio, even when you filter the table | 24% of a ₹1,000 portfolio |

**Partial** means some figures are missing. Check the row counts and data notes. A holding with a known price can contribute to value even if its cost is missing. Overview compares cost and gain only for holdings with both a price and a reliable cost. A zero cost makes the percentage return unavailable.

<details>
<summary>How Kite Lens counts holdings</summary>

- Listed quantities include regular shares, shares awaiting settlement (T1) and collateral. Shares financed through the Margin Trading Facility (MTF) are excluded.
- Pledged fund units are counted once. If a listed ISIN matches a fund symbol with positive units, Kite Lens counts the fund rows and shows a possible duplicate warning.
- Holdings shows fund folios separately. Overview combines them when ranking investments.
- Sorting uses the original precision, so displayed amounts can look equal. Unavailable values sort last.

</details>

## If something goes wrong

| What you see | What to try |
| --- | --- |
| Python is missing or too old | Install Python 3.11 or newer, reopen the terminal and start again. On Linux, make sure your Python installation includes `venv` and `pip`. |
| Setup or download failed | Check your internet connection and make sure you can save files in the Kite Lens folder. Run the launcher again. |
| Kite request failed | Check your connection and restart. If Kite reports an expired session, the launcher prompts for login once and retries. If the request still fails, share only the command name and exit code shown in parentheses. |
| **Stale balances** | The last update failed. Check the timestamp before using the saved figures. Try **Refresh** again. |
| Login expired or account changed | Stop Kite Lens with **Ctrl+C** and restart it. Follow Kite’s login prompts. The app checks your account before showing saved balances. |

## Keep your data private

Kite Lens saves the latest successful update for each account and each observed IST day in `data/portfolio.sqlite3`. **This file contains unencrypted financial data.** Keep the folder private and leave it out of shared drives and bug reports. The database also holds preferences and cached closing prices. **Settings → Clear local history** removes all saved days and cached prices for this account after confirmation, including the current snapshot. Preferences remain. Refresh to begin again. Hiding amounts only changes what appears on screen.

The file contains a hash of your account ID, investment details, quantities, prices, costs, exchanges, NAV dates and data notes. Kite Lens leaves credentials and login management to Kite CLI.

## For developers

The launcher creates a Python environment in `.venv` and installs pinned dependencies when `requirements.lock` changes. It uses Kite from your system path when available. Otherwise, it downloads the [official Kite CLI v0.2.11 release](https://github.com/zerodha/kite-cli/releases/tag/v0.2.11), verifies its SHA-256 checksum and installs it under `.runtime`.

In an activated Python 3.11+ virtual environment, run these commands from the project folder.

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
python tests/smoke_launcher.py
```

Tests use synthetic Kite responses and temporary storage. The launcher test checks first and repeat starts in a temporary copy and may need internet access to install packages.

For the optional browser checks, install Google Chrome and run the commands below in your development environment. The checks exercise all four pages in light and dark themes at five screen widths. All changes, including clearing history, use temporary test accounts and databases.

```sh
python -m pip install playwright==1.66.1
python -m tests.smoke_ui
```

See [the project plan](plan.md) for scope and calculation rules. Charts use a locally bundled copy of [Chart.js 4.4.9](kite_lens/static/chart.LICENSE.md).

Kite Lens uses the [MIT licence](LICENSE). Kite CLI is a separate project with its own licence.
