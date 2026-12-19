-- Run once in the Supabase SQL editor after the first migration.
--
-- The backend is the only reader and writer of game tables: it connects with a database role
-- (DATABASE_URL), which bypasses RLS. Enabling RLS with no policies makes every table
-- unreachable for the `anon` and `authenticated` roles, so a client holding the public anon key
-- cannot read or change rows through Supabase's REST API, whatever the backend permits.
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY[
    'rooms', 'participants', 'characters', 'campaigns', 'maps', 'map_tokens',
    'combats', 'dice_rolls', 'chat_messages', 'game_events', 'alembic_version'
  ] LOOP
    EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('REVOKE ALL ON public.%I FROM anon, authenticated', t);
  END LOOP;
END $$;

-- Realtime: private channels (`room:<id>:dm`, `room:<id>:p:<participant>`) are broadcast by the
-- backend with the service-role key. With no policy on realtime.messages, clients cannot
-- subscribe to private topics either. Letting clients listen to them needs a Realtime-capable
-- JWT per guest and matching policies; that is intentionally not part of this MVP.
