-- Migration 007: mensajes de la propuesta vigente (T-0041, hallazgo de la prueba del 2026-12-03)
-- Al regenerar o editar, WF32 manda una propuesta nueva y la anterior seguía con botones vivos: aprobar la vieja aprobaba
-- el texto nuevo. Ahora WF32 guarda aquí los message_id de la propuesta vigente y, al enviar otra, quita los botones de la anterior.
-- Columna nueva y opcional; no cambia nada existente. Aplicar con apply_migration (nombre: review_message_ids).
alter table public.content_items add column if not exists review_message_ids bigint[];
