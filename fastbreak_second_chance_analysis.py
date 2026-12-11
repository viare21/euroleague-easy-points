import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import os

# ============================================================
# 0. PATHS 
# ============================================================

try:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
except NameError:
    BASE_DIR = os.getcwd()  # fallback when running cell-by-cell 

DATA_DIR = os.path.join(BASE_DIR, "..", "csv_euroleague")
IMAGES_DIR = os.path.join(BASE_DIR, "images")
os.makedirs(IMAGES_DIR, exist_ok=True)

# Every table printed below is also kept here and written to one Excel file at the end,
# one sheet per table (a bit like tabout in Stata)
TABLES = {}


def keep(name, table):
    """Store a printed table under a sheet name (max 31 characters) and return it unchanged."""
    TABLES[name] = table
    return table


SEASONS = [f'E{y}' for y in range(2015, 2026)]
EASY_PARTS = ['fast_break_points', 'second_chance_points', 'turnover_points']
EASY_COLS = ['easy_points'] + EASY_PARTS

# ============================================================
# 1. LOAD DATA
# ============================================================

comparison = pd.read_csv(os.path.join(DATA_DIR, "euroleague_comparison.csv"))
header = pd.read_csv(os.path.join(DATA_DIR, "euroleague_header.csv"))

# ============================================================
# 2. DETERMINE THE WINNER OF EACH GAME (from header)
# ============================================================

games = (header
         .query("season_code in @SEASONS")
         [['game_id', 'season_code', 'team_id_a', 'team_id_b', 'score_a', 'score_b']]
         .assign(winner_id=lambda d: np.where(d['score_a'] > d['score_b'], d['team_id_a'], d['team_id_b']),
                 margin=lambda d: (d['score_a'] - d['score_b']).abs()))

print(f"Games in scope (E2015-E2025): {len(games)}")

# ============================================================
# 3. BUILD "EASY POINTS" (fast break + second chance + turnover points)
# PER TEAM PER GAME
# ============================================================

# ============================================================
# 3.1 DATA QUALITY CHECK: make sure fast break / second chance /
# turnover points are populated across the whole 2015-2025 range
# ============================================================

check_cols = [f'{part}_{side}' for part in EASY_PARTS for side in ['a', 'b']]


def easy_points(d, side):
    """Fast break + second chance + turnover points for one side ('a' or 'b')."""
    return d[[f'{part}_{side}' for part in EASY_PARTS]].sum(axis=1, min_count=len(EASY_PARTS))


comparison_scope = (comparison
                    .loc[lambda d: d['game_id'].isin(games['game_id'])]
                    .assign(any_missing=lambda d: d[check_cols].isna().any(axis=1),
                            easy_points_a=lambda d: easy_points(d, 'a'),
                            easy_points_b=lambda d: easy_points(d, 'b')))

print("=== Missing values check (within season scope) ===")
print(keep('missing_values', comparison_scope[check_cols].isna().sum()))

print("\n=== Games with at least one missing value, by season ===")
print(keep('missing_by_season', comparison_scope.groupby('season_code')['any_missing'].sum()))

# ============================================================
# 4. RESHAPE TO LONG FORMAT (one row per team per game), FLAG WIN/LOSS
# ============================================================


def one_side(d, side):
    """Columns of one side ('a' or 'b'), with the suffix removed."""
    cols = ['team_id'] + EASY_COLS
    return (d[['game_id'] + [f'{c}_{side}' for c in cols]]
            .rename(columns={f'{c}_{side}': c for c in cols}))


team_long = (pd.concat([one_side(comparison_scope, 'a'), one_side(comparison_scope, 'b')], ignore_index=True)
             .merge(games[['game_id', 'winner_id']], on='game_id', how='left')
             .assign(result=lambda d: np.where(d['team_id'] == d['winner_id'], 'Win', 'Loss')))

# ============================================================
# 5. WINNERS vs LOSERS: AVERAGE EASY POINTS PER GAME
# ============================================================

result_avg = (team_long
              .groupby('result')[EASY_COLS]
              .mean()
              .round(2))
print("\n=== Average points per game, Winners vs Losers ===")
print(keep('winners_vs_losers', result_avg))

# ============================================================
# 6. HOW OFTEN DOES THE TEAM WITH MORE EASY POINTS ACTUALLY WIN?
# ============================================================

pivot_easy = (comparison_scope[['game_id', 'easy_points_a', 'easy_points_b']]
              .merge(games[['game_id', 'team_id_a', 'team_id_b', 'winner_id']], on='game_id', how='left')
              .assign(easy_points_leader=lambda d: np.select(
                  [d['easy_points_a'] > d['easy_points_b'],
                   d['easy_points_b'] > d['easy_points_a']],
                  [d['team_id_a'], d['team_id_b']],
                  default='Tie')))

pivot_easy_no_tie = (pivot_easy
                     .query("easy_points_leader != 'Tie'")
                     .assign(leader_won=lambda d: d['easy_points_leader'] == d['winner_id']))

leader_win_rate = pivot_easy_no_tie['leader_won'].mean() * 100
print(f"\nGames where the 'easy points' leader also won the game: {leader_win_rate:.1f}%")
print(f"(Ties in easy points excluded: {len(pivot_easy) - len(pivot_easy_no_tie)} games)")

# ============================================================
# 7. CORRELATION: EASY POINTS DIFFERENTIAL vs FINAL SCORE DIFFERENTIAL
# ============================================================

comparison_scope = (comparison_scope
                    .merge(games[['game_id', 'score_a', 'score_b']], on='game_id', how='left')
                    .assign(easy_points_diff=lambda d: d['easy_points_a'] - d['easy_points_b'],
                            final_score_diff=lambda d: d['score_a'] - d['score_b']))

correlation = comparison_scope['easy_points_diff'].corr(comparison_scope['final_score_diff'])
print(f"\nCorrelation (easy points differential vs final score differential): {correlation:.3f}")

# ============================================================
# 8. PLOT 1: WINNERS vs LOSERS, BAR CHART
# ============================================================

# Light palette (same as the HTML report)
BG_COLOR = '#FBFCEE'      # figure and axes background
BORDER_COLOR = '#D6DFA8'  # spines and grid
TEXT_COLOR = '#16233F'    # titles, labels, ticks
WIN_COLOR = '#3E8E4F'     # green
LOSS_COLOR = '#C6564F'    # coral

fig_bar, ax = plt.subplots(figsize=(7, 5.5))
fig_bar.patch.set_facecolor(BG_COLOR)
ax.set_facecolor(BG_COLOR)

categories = ['Fast break', 'Second chance', 'Turnover points', 'Easy points\n(combined)']
bar_cols = EASY_PARTS + ['easy_points']   # same order as the categories
win_vals = result_avg.loc['Win', bar_cols].tolist()
loss_vals = result_avg.loc['Loss', bar_cols].tolist()

x = range(len(categories))
width = 0.35

bars_win = ax.bar([i - width/2 for i in x], win_vals, width, label='Winners', color=WIN_COLOR)
bars_loss = ax.bar([i + width/2 for i in x], loss_vals, width, label='Losers', color=LOSS_COLOR)

ax.set_xticks(x)
ax.set_xticklabels(categories, color=TEXT_COLOR)
ax.set_ylabel('Points per game', color=TEXT_COLOR)
ax.set_title('Fast break, second chance & turnover points\nWinners vs Losers (2015-2025)', color=TEXT_COLOR)

ax.tick_params(colors=TEXT_COLOR)
for spine in ax.spines.values():
    spine.set_color(BORDER_COLOR)

legend = ax.legend(facecolor=BG_COLOR, edgecolor=BORDER_COLOR)
plt.setp(legend.get_texts(), color=TEXT_COLOR)

for bars in [bars_win, bars_loss]:
    for bar in bars:
        height = bar.get_height()
        ax.text(bar.get_x() + bar.get_width()/2, height + 0.15, f'{height:.1f}', ha='center', fontweight='bold', color=TEXT_COLOR, fontsize=9)

plt.tight_layout()
fig_bar.savefig(os.path.join(IMAGES_DIR, 'winners_vs_losers_easy_points.png'), dpi=150, facecolor=fig_bar.get_facecolor(), pad_inches=0.3)
plt.show()

# ============================================================
# 9. PLOT 2: SCATTER, EASY POINTS DIFFERENTIAL vs FINAL SCORE DIFFERENTIAL
# ============================================================

fig_scatter, ax = plt.subplots(figsize=(7.5, 6.5))
fig_scatter.patch.set_facecolor(BG_COLOR)
ax.set_facecolor(BG_COLOR)

ax.scatter(comparison_scope['easy_points_diff'], comparison_scope['final_score_diff'],
           alpha=0.25, s=15, color=WIN_COLOR)

ax.axhline(0, color=TEXT_COLOR, linewidth=0.8)
ax.axvline(0, color=TEXT_COLOR, linewidth=0.8)

ax.set_xlabel('Easy points differential (Team A minus Team B)', color=TEXT_COLOR)
ax.set_ylabel('Final score differential (Team A minus Team B)', color=TEXT_COLOR)
ax.set_title(f'Easy points vs final score differential\ncorrelation = {correlation:.2f}', color=TEXT_COLOR)

ax.tick_params(colors=TEXT_COLOR)
for spine in ax.spines.values():
    spine.set_color(BORDER_COLOR)

plt.tight_layout()
fig_scatter.savefig(os.path.join(IMAGES_DIR, 'easy_points_vs_score_diff_scatter.png'), dpi=150, facecolor=fig_scatter.get_facecolor(), pad_inches=0.3)
plt.show()

# ============================================================
# EXPORT: ALL PRINTED TABLES TO EXCEL, ONE SHEET PER TABLE
# ============================================================

with pd.ExcelWriter(os.path.join(BASE_DIR, "easy_points_tables.xlsx")) as xl:
    for name, table in TABLES.items():
        table.to_excel(xl, sheet_name=name)
print(f"\nTables saved to easy_points_tables.xlsx ({len(TABLES)} sheets)")
