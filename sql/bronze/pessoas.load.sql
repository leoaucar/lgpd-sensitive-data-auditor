-- COPY INTO remembers the files it has loaded and skips them, even if they changed.
COPY INTO bronze.pessoas
FROM (
  SELECT
    id_pessoa,
    id_familia,
    cpf,
    nis,
    data_nasc,
    sexo,
    raca_cor,
    deficiencia,
    cep,
    is_synthetic,
    _metadata.file_name AS _source_file
  FROM '{{volume}}/'
)
FILEFORMAT = CSV
FILES = ('{{file_name}}')
FORMAT_OPTIONS ('header' = 'true', 'encoding' = 'UTF-8');
