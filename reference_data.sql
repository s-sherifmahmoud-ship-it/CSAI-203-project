-- Reference data seeded idempotently at startup (INSERT IGNORE).
-- MET values follow the 2011 Compendium of Physical Activities (Ainsworth et al.).
-- NOTE: the team must verify each value against the Compendium before the
-- final submission.
INSERT IGNORE INTO exercise_types (name, light_met, moderate_met, vigorous_met) VALUES
    ('Walking',           2.8, 3.5,  5.0),
    ('Running',           7.0, 9.8, 11.8),
    ('Cycling',           4.0, 8.0, 10.0),
    ('Swimming',          5.8, 8.3,  9.8),
    ('Yoga',              2.0, 2.5,  4.0),
    ('Strength training', 3.0, 3.5,  6.0);

-- Badge definitions (awarded in the final phase, FR-19).
INSERT IGNORE INTO badges (name, description, condition_key) VALUES
    ('First Log',            'Save your first health record.',              'first_log'),
    ('First Goal Completed', 'Complete your first fitness goal.',           'first_goal_completed'),
    ('7-Day Streak',         'Reach a 7-day consistency streak.',           'streak_7'),
    ('Hydration Hero',       'Meet your water target 5 days in a row.',     'hydration_hero'),
    ('Sleep Champion',       'Meet your sleep target 5 days in a row.',     'sleep_champion'),
    ('100,000 Total Steps',  'Log 100,000 steps in total.',                 'steps_100k'),
    ('Weight Goal Reached',  'Reach your target weight goal.',              'weight_goal_reached');
