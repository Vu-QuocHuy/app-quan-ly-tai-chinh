-- Retire server rows for flags whose behavior is now always local or removed.
delete from public.app_feature_flags
where key in (
  'ai.router.failover',
  'ai.classify.local',
  'ai.extract.thinking_low',
  'ai.extract.image_1600',
  'ai.extract.precheck_dedup',
  'ai.extract.validator',
  'external_rates'
);
