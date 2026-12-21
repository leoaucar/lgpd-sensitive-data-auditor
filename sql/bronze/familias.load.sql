-- COPY INTO remembers the files it has loaded and skips them, even if they changed.
COPY INTO bronze.familias
FROM (
  SELECT
    id_familia,
    renda_per_capita,
    is_synthetic,
    _metadata.file_name AS _source_file
  FROM '{{volume}}/'
)
FILEFORMAT = CSV
FILES = ('{{file_name}}')
FORMAT_OPTIONS ('header' = 'true', 'encoding' = 'UTF-8');
