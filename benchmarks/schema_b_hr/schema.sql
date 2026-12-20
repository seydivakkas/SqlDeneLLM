-- Benchmark Schema B: İnsan Kaynakları (hr_eval)
CREATE SCHEMA IF NOT EXISTS hr_eval;

CREATE TABLE IF NOT EXISTS hr_eval.departments (
    dept_id INT PRIMARY KEY,
    dept_name TEXT NOT NULL,
    location TEXT NOT NULL,
    annual_budget NUMERIC(14, 2) NOT NULL
);

CREATE TABLE IF NOT EXISTS hr_eval.employees (
    emp_id INT PRIMARY KEY,
    full_name TEXT NOT NULL,
    dept_id INT NOT NULL REFERENCES hr_eval.departments(dept_id),
    hire_date DATE NOT NULL,
    monthly_salary NUMERIC(12, 2) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS hr_eval.leave_requests (
    leave_id INT PRIMARY KEY,
    emp_id INT NOT NULL REFERENCES hr_eval.employees(emp_id),
    leave_type TEXT NOT NULL,
    days_count INT NOT NULL,
    approved BOOLEAN NOT NULL
);
