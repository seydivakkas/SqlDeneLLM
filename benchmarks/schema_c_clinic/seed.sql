-- Benchmark Schema C Seed (clinic_eval)
TRUNCATE clinic_eval.visits, clinic_eval.patients, clinic_eval.clinics RESTART IDENTITY CASCADE;

INSERT INTO clinic_eval.clinics (clinic_id, clinic_name, floor_no) VALUES
    (1, 'Kardiyoloji', 2),
    (2, 'Ortopedi', 1),
    (3, 'Dahiliye', 3);

INSERT INTO clinic_eval.patients (patient_id, patient_name, birth_year, city) VALUES
    (1, 'Selin Aydın', 1988, 'İstanbul'),
    (2, 'Kemal Arslan', 1975, 'Ankara'),
    (3, 'Merve Koç', 1994, 'Bursa'),
    (4, 'Okan Kurt', 1969, 'İstanbul');

INSERT INTO clinic_eval.visits (visit_id, patient_id, clinic_id, visit_date, visit_fee, visit_status) VALUES
    (1, 1, 1, '2026-03-10', 1200.00, 'completed'),
    (2, 2, 2, '2026-03-14', 950.00, 'completed'),
    (3, 3, 3, '2026-04-02', 700.00, 'cancelled'),
    (4, 4, 1, '2026-04-11', 1500.00, 'completed'),
    (5, 1, 3, '2026-04-18', 800.00, 'completed');
