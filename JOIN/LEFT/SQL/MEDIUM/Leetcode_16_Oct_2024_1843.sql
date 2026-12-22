-- 1843. Suspicious Bank Accounts
-- SQL Schema

-- Table: Accounts
-- +----------------+------+
-- | Column Name    | Type |
-- +----------------+------+
-- | account_id     | int  |
-- | max_income     | int  |
-- +----------------+------+
-- account_id is the primary key for this table.
-- Each row contains information about the maximum monthly income for one bank account.

-- Table: Transactions
-- +----------------+----------+
-- | Column Name    | Type     |
-- +----------------+----------+
-- | transaction_id | int      |
-- | account_id     | int      |
-- | type           | ENUM     |
-- | amount         | int      |
-- | day            | datetime |
-- +----------------+----------+
-- transaction_id is the primary key for this table.
-- Each row contains information about one transaction.
-- type is ENUM ('Creditor','Debtor') where 'Creditor' means the user deposited money into their account and 
-- 'Debtor' means the user withdrew money from their account.
-- amount is the amount of money depositied/withdrawn during the transaction.

-- Write an  SQL query to report the IDs of all suspicious bank accounts.

-- A bank account is suspicious if the total income exceeds the max_income for this account 
-- for two or more consecutive months. The total income of an account in some month is
-- the sum of all its deposits in that month (i.e., transactions of the type 'Creditor').
-- Return the result table in ascending order by transaction_id.

-- Accounts table:
-- +------------+------------+
-- | account_id | max_income |
-- +------------+------------+
-- | 3          | 21000      |
-- | 4          | 10400      |
-- +------------+------------+

-- Transactions table:
-- +----------------+------------+----------+--------+---------------------+
-- | transaction_id | account_id | type     | amount | day                 |
-- +----------------+------------+----------+--------+---------------------+
-- | 2              | 3          | Creditor | 107100 | 2021-06-02 11:38:14 |
-- | 4              | 4          | Creditor | 10400  | 2021-06-20 12:39:18 |
-- | 11             | 4          | Debtor   | 58800  | 2021-07-23 12:41:55 |
-- | 1              | 4          | Creditor | 49300  | 2021-05-03 16:11:04 |
-- | 15             | 3          | Debtor   | 75500  | 2021-05-23 14:40:20 |
-- | 10             | 3          | Creditor | 102100 | 2021-06-15 10:37:16 |
-- | 14             | 4          | Creditor | 56300  | 2021-07-21 12:12:25 |
-- | 19             | 4          | Debtor   | 101100 | 2021-05-09 15:21:49 |
-- | 8              | 3          | Creditor | 64900  | 2021-07-26 15:09:56 |
-- | 7              | 3          | Creditor | 90900  | 2021-06-14 11:23:07 |
-- +----------------+------------+----------+--------+---------------------+

-- Result table:
-- +------------+
-- | account_id |
-- +------------+
-- | 3          |
-- +------------+

-- For account 3:
-- - In 6-2021, the user had an income of 107100 + 102100 + 90900 = 300100.
-- - In 7-2021, the user had an income of 64900.
-- We can see that the income exceeded the max income of 21000 for two consecutive months, so we include 3 in the result table.

-- For account 4:
-- - In 5-2021, the user had an income of 49300.
-- - In 6-2021, the user had an income of 10400.
-- - In 7-2021, the user had an income of 56300.
-- We can see that the income exceeded the max income in May and July, but not in June.
-- Since the account did not exceed the max income for two consecutive months, we do not include it in the result table.

drop table Accounts;
drop table Transactions;
Create table If Not Exists Accounts (account_id int, max_income int);
Create table If Not Exists Transactions (transaction_id int, account_id int, type ENUM('creditor', 'debtor'), amount int, day datetime);
Truncate table Accounts;
INSERT INTO Accounts (account_id, max_income) VALUES (3, 21000), (4, 10400);
Truncate table Transactions;
INSERT INTO Transactions (transaction_id, account_id, type, amount, day)
VALUES
('2',  '3', 'Creditor', '107100', '2021-06-02 11:38:14'),
('4',  '4', 'Creditor', '10400',  '2021-06-20 12:39:18'),
('11', '4', 'Debtor',   '58800',  '2021-07-23 12:41:55'),
('1',  '4', 'Creditor', '49300',  '2021-05-03 16:11:04'),
('15', '3', 'Debtor',   '75500',  '2021-05-23 14:40:20'),
('10', '3', 'Creditor', '102100', '2021-06-15 10:37:16'),
('14', '4', 'Creditor', '56300',  '2021-07-21 12:12:25'),
('19', '4', 'Debtor',   '101100', '2021-05-09 15:21:49'),
('8',  '3', 'Creditor', '64900',  '2021-07-26 15:09:56'),
('7',  '3', 'Creditor', '90900',  '2021-06-14 11:23:07');

--- wrong answer
WITH cte as(
SELECT account_id,YEAR(day) AS yr,month(day) as mo,SUM(IF(type='Debitor',-amount,amount)) as curr_balance
FROM Transactions
GROUP BY account_id,YEAR(day),month(day)
)
SELECT a.account_id,
FROM Accounts a
LEFT JOIN cte c
ON a.account_id=c.account_id
WHERE curr_balance > max_income;


-- m2 

WITH user_transaction_history as (
    SELECT a.account_id,
        a.max_income,
        DATE_FORMAT(day,'%Y-%m-01') AS trans_mth,
        SUM(amount) as credited_amt
    FROM Accounts a 
    JOIN Transactions t 
    ON a.account_id = t.account_id
    WHERE t.type = 'Creditor'
    GROUP BY a.account_id,
            a.max_income,
            DATE_FORMAT(day,'%Y-%m-01')
),
consecutive_mth_info as (
    SELECT account_id,
        trans_mth,
        LEAD(trans_mth) OVER (PARTITION BY account_id ORDER BY trans_mth) AS nxt_mth
    FROM user_transaction_history
    WHERE credited_amt > max_income
)
SELECT DISTINCT account_id
FROM consecutive_mth_info
WHERE TIMESTAMPDIFF(month, trans_mth,nxt_mth) = 1
ORDER BY 1
;



-- improve: self-join runs before the max_income filter, so every month pair is built; filter credited_amt > max_income inside the CTE first (like m2)
-- m3 5 Dec,2026
WITH account_credit_info AS(
    SELECT
        account_id,
        DATE_FORMAT(day, '%Y-%m-01') AS transaction_month,
        SUM(amount) AS total_amount
    FROM Transactions
    WHERE
        type = 'Creditor'
    GROUP BY 
        account_id,
        DATE_FORMAT(day, '%Y-%m-01')
),
full_account_info AS (
    SELECT 
        aci.account_id,
        aci.total_amount,
        aci_next.total_amount AS next_total_amount 
    FROM account_credit_info aci
    JOIN account_credit_info aci_next
    ON aci.account_id = aci_next.account_id
    AND TIMESTAMPDIFF(MONTH, aci.transaction_month, aci_next.transaction_month) = 1
    -- wrong (kept for learning): misses Dec -> Jan, because MONTH(Jan) = 1 but MONTH(Dec)+1 = 13, and the YEAR check also fails
    -- AND MONTH(aci_next.transaction_month) = MONTH(aci.transaction_month)+1
    -- AND YEAR(aci_next.transaction_month) = YEAR(aci.transaction_month)
)
SELECT 
    DISTINCT a.account_id
FROM full_account_info fai
JOIN Accounts a
ON a.account_id = fai.account_id
WHERE 
    fai.total_amount > a.max_income
    AND fai.next_total_amount > a.max_income
ORDER BY 
    account_id;