-- 1. One row per account with its 12-month outcome: did it reach 90+ days late within 12 months?
CREATE OR REPLACE TABLE accounts AS
WITH bad AS (SELECT DISTINCT account_id FROM monthly WHERE dpd_bucket = 4 AND months_on_book <= 12)
SELECT l.*,
  CASE WHEN CAST(l.issue_date AS DATE) <= DATE '2025-11-01'
       THEN CASE WHEN bad.account_id IS NULL THEN 0 ELSE 1 END
  END AS default_12m
FROM loans l LEFT JOIN bad ON l.account_id = bad.account_id;

-- 2. Vintage curve: share of each issue quarter that has reached 90+ by month N.
-- Only months that EVERY loan in the quarter has lived through are shown.
CREATE OR REPLACE TABLE vintage AS
WITH a AS (
  SELECT account_id, product, DATE_TRUNC('quarter', CAST(issue_date AS DATE))::DATE AS vintage_quarter,
         DATE_DIFF('month', CAST(issue_date AS DATE), DATE '2026-11-01') AS age
  FROM loans),
q AS (SELECT vintage_quarter, COUNT(*) AS accounts, MIN(age) AS max_mob FROM a GROUP BY 1),
d AS (SELECT account_id, MIN(months_on_book) AS default_mob FROM monthly WHERE dpd_bucket = 4 GROUP BY 1)
SELECT q.vintage_quarter, s.mob AS months_on_book, q.accounts,
       COUNT(d.account_id) * 1.0 / q.accounts AS cumulative_default_rate
FROM q
JOIN (SELECT UNNEST(RANGE(1, 25)) AS mob) s ON s.mob <= q.max_mob
JOIN a ON a.vintage_quarter = q.vintage_quarter
LEFT JOIN d ON d.account_id = a.account_id AND d.default_mob <= s.mob
GROUP BY q.vintage_quarter, s.mob, q.accounts ORDER BY 1, 2;

-- 3. Roll rates: movement between lateness buckets from one month to the next.
CREATE OR REPLACE TABLE roll_rate AS
WITH moves AS (
  SELECT a.dpd_bucket AS from_bucket, b.dpd_bucket AS to_bucket, COUNT(*) AS n
  FROM monthly a JOIN monthly b ON a.account_id = b.account_id AND b.months_on_book = a.months_on_book + 1
  GROUP BY 1, 2)
SELECT from_bucket, to_bucket, n, n * 1.0 / SUM(n) OVER (PARTITION BY from_bucket) AS roll_rate
FROM moves ORDER BY 1, 2;

-- 4. Portfolio each month: balance and share of balance 30+ days late (written-off month included).
CREATE OR REPLACE TABLE portfolio AS
SELECT report_month, COUNT(*) AS open_accounts, SUM(balance) AS balance,
       SUM(CASE WHEN dpd_bucket >= 2 THEN balance ELSE 0 END) / SUM(balance) AS share_30_plus
FROM monthly GROUP BY 1 ORDER BY 1;
