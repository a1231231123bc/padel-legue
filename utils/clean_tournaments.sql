-- Очистка данных турниров.
-- Порядок удаления учитывает FK (tournament_matches и tournament_participants ссылаются на tournaments).
-- Запуск: docker compose exec -T postgres psql -U postgres -d padelbook -f utils/clean_tournaments.sql
-- Или: psql -U postgres -d padelbook -f utils/clean_tournaments.sql

BEGIN;

-- 1. Обнулить ссылки на игроков в матчах (иначе DELETE participants может конфликтовать)
UPDATE tournament_matches SET
  team1_player1_id = NULL,
  team1_player2_id = NULL,
  team2_player1_id = NULL,
  team2_player2_id = NULL,
  submitted_by_id = NULL;

-- 2. Удалить участников турниров
DELETE FROM tournament_participants;

-- 3. Удалить матчи
DELETE FROM tournament_matches;

-- 4. Удалить турниры
DELETE FROM tournaments;

COMMIT;
