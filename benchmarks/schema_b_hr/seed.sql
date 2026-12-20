-- Benchmark Schema B Seed (hr_eval)
TRUNCATE hr_eval.leave_requests, hr_eval.employees, hr_eval.departments RESTART IDENTITY CASCADE;

INSERT INTO hr_eval.departments (dept_id, dept_name, location, annual_budget) VALUES
    (1, 'Mühendislik', 'İstanbul', 5000000.00),
    (2, 'Finans', 'Ankara', 2400000.00),
    (3, 'Operasyon', 'İzmir', 3100000.00);

INSERT INTO hr_eval.employees (emp_id, full_name, dept_id, hire_date, monthly_salary, is_active) VALUES
    (101, 'Ahmet Yılmaz', 1, '2023-02-10', 95000.00, TRUE),
    (102, 'Zeynep Kaya', 1, '2024-06-01', 88000.00, TRUE),
    (103, 'Mehmet Demir', 2, '2022-09-15', 76000.00, TRUE),
    (104, 'Elif Çelik', 2, '2025-01-20', 64000.00, FALSE),
    (105, 'Burak Şahin', 3, '2024-03-12', 71000.00, TRUE);

INSERT INTO hr_eval.leave_requests (leave_id, emp_id, leave_type, days_count, approved) VALUES
    (1, 101, 'Yıllık', 5, TRUE),
    (2, 102, 'Sağlık', 3, TRUE),
    (3, 103, 'Yıllık', 7, FALSE),
    (4, 105, 'Mazeret', 2, TRUE);
