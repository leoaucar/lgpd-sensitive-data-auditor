-- COPY INTO remembers the files it has loaded and skips them, even if they changed.
COPY INTO bronze.atendimentos
FROM (
  SELECT
    id_atendimento,
    id_pessoa,
    data_atendimento,
    obs,
    cod_ref,
    cod_equipamento,
    protocolo,
    is_synthetic,
    _metadata.file_name AS _source_file
  FROM '{{volume}}/'
)
FILEFORMAT = CSV
FILES = ('{{file_name}}')
FORMAT_OPTIONS ('header' = 'true', 'encoding' = 'UTF-8');
