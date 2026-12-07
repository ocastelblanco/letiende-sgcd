-- Migration 008: retención de 12 meses de datos personales (T-0041, docs/security.md §1, BASE-24)
-- Política: review_actions (nombre, ID de Telegram y texto de ediciones y objeciones) y content_items.notes se
-- conservan 12 meses, sin anonimizar; pasado ese plazo se borran. No se borran las piezas (content_items): tienen
-- claves foráneas desde metrics, publish_log y error_log. Solo se vacía la nota.
-- Aplicar con apply_migration (nombre: retencion_12_meses). Requiere pg_cron (se instala aquí).

create or replace function public.purge_personal_data(retention interval default interval '12 months')
returns table (review_actions_deleted bigint, notes_cleared bigint)
language plpgsql
security invoker
set search_path = ''
as $$
declare
  v_actions bigint;
  v_notes bigint;
begin
  delete from public.review_actions where created_at < now() - retention;
  get diagnostics v_actions = row_count;

  update public.content_items set notes = null
   where notes is not null and created_at < now() - retention;
  get diagnostics v_notes = row_count;

  return query select v_actions, v_notes;
end;
$$;

-- Solo la llave service_role y el propio cron (rol postgres) pueden ejecutarla.
revoke all on function public.purge_personal_data(interval) from public, anon, authenticated;
grant execute on function public.purge_personal_data(interval) to service_role;

create extension if not exists pg_cron with schema pg_catalog;

-- Cada día a las 08:00 UTC (03:00 en Bogotá). Idempotente: reemplaza el job si ya existe.
select cron.unschedule(jobid) from cron.job where jobname = 'purge-personal-data';
select cron.schedule('purge-personal-data', '0 8 * * *', $$select public.purge_personal_data()$$);
