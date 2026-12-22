-- 580. Count Student Number in Departments
-- Description
-- Table: Student
-- +--------------+---------+
-- | Column Name  | Type    |
-- +--------------+---------+
-- | student_id   | int     |
-- | student_name | varchar |
-- | gender       | varchar |
-- | dept_id      | int     |
-- +--------------+---------+
-- student_id is the primary key (column with unique values) for this table.
-- dept_id is a foreign key (reference column) to dept_id in the Department tables.
-- Each row of this table indicates the name of a student, their gender, and the id of their department.

-- Table: Department
-- +-------------+---------+
-- | Column Name | Type    |
-- +-------------+---------+
-- | dept_id     | int     |
-- | dept_name   | varchar |
-- +-------------+---------+
-- dept_id is the primary key (column with unique values) for this table.
-- Each row of this table contains the id and the name of a department.

-- Write a solution to report the respective department name and number of students majoring in each department for all departments in the Department table (even ones with no current students).
-- Return the result table ordered by student_number in descending order. In case of a tie, order them by dept_name alphabetically.
-- The result format is in the following example.

-- Example 1:
-- Input: 
-- Student table:
-- +------------+--------------+--------+---------+
-- | student_id | student_name | gender | dept_id |
-- +------------+--------------+--------+---------+
-- | 1          | Jack         | M      | 1       |
-- | 2          | Jane         | F      | 1       |
-- | 3          | Mark         | M      | 2       |
-- +------------+--------------+--------+---------+
-- Department table:
-- +---------+-------------+
-- | dept_id | dept_name   |
-- +---------+-------------+
-- | 1       | Engineering |
-- | 2       | Science     |
-- | 3       | Law         |
-- +---------+-------------+
-- Output: 
-- +-------------+----------------+
-- | dept_name   | student_number |
-- +-------------+----------------+
-- | Engineering | 2              |
-- | Science     | 1              |
-- | Law         | 0              |
-- +-------------+----------------+

DROP TABLE Department;

CREATE TABLE Department (
    dept_id INT PRIMARY KEY,
    dept_name VARCHAR(50)
);
DROP TABLE Student;

CREATE TABLE Student (
    student_id INT PRIMARY KEY,
    student_name VARCHAR(50),
    gender VARCHAR(10),
    dept_id INT,
    FOREIGN KEY (dept_id) REFERENCES Department(dept_id)
);

INSERT INTO Department (dept_id, dept_name)
VALUES 
(1, 'Engineering'),
(2, 'Science'),
(3, 'Law');

INSERT INTO Student (student_id, student_name, gender, dept_id)
VALUES
(1, 'Jack', 'M', 1),
(2, 'Jane', 'F', 1),
(3, 'Mark', 'M', 2);

-- improve: GROUP BY d.dept_name only - two departments sharing a name would merge into one row; group by d.dept_id, d.dept_name like m2
-- improve: IFNULL around COUNT is redundant, COUNT never returns NULL (it already gives 0 for unmatched departments)
--m1
SELECT d.dept_name,IFNULL(COUNT(student_id),0) as student_number
FROM Department d
LEFT JOIN Student s
ON d.dept_id=s.dept_id
group by d.dept_name
ORDER BY 2 DESC, 1;

-- m2
SELECT 
    d.dept_name,
    COUNT(s.student_id) AS student_number
FROM Department d
LEFT JOIN Student s
    ON d.dept_id = s.dept_id
GROUP BY d.dept_id, d.dept_name
ORDER BY student_number DESC, dept_name;

-- m3
WITH student_info AS (
    SELECT
        dept_id,
        COUNT(student_id) AS student_number
    FROM Student
    GROUP BY 
        dept_id
)
SELECT
    d.dept_name,
    COALESCE(si.student_number, 0) AS student_number
FROM Department d
LEFT JOIN student_info si
ON si.dept_id=d.dept_id
ORDER BY
    student_number DESC,
    dept_name ;
