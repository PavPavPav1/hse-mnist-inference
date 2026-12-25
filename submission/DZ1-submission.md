# ДЗ1 — данные для сдачи

Студент: Есипёнок Павел.
Таблица: https://docs.google.com/spreadsheets/d/1V1sgC0JO_Ov59WRozaloqJ3Io4G4Hnt7nnNshwphb04/edit?gid=0#gid=0
Лист: Лист1. Строка: 22. Заполняемые ячейки: B22:E22.

| Ячейка | Поле | Значение |
|---|---|---|
| B22 | Образ | `ghcr.io/pavpavpav1/hse-mnist-inference@sha256:2d940e518676890353ed75fee5e9a13412886a295daf8e1c1675978c6e9664f9` |
| C22 | Тип | `rest` |
| D22 | Имя-модели | `mnist` |
| E22 | Порт | `8080` |

Файл DZ1-row-B22-E22.tsv содержит одну строку без заголовка. Его содержимое можно скопировать и вставить начиная с B22; будут заполнены четыре поля. Колонки с результатами и комментариями не заполняются студентом. Значение `rest` соответствует обозначению HTTP/JSON на первом листе таблицы; в Kubernetes check.yaml транспорт указан как `http`.

Репозиторий: https://github.com/PavPavPav1/hse-mnist-inference
Успешные проверки CI: https://github.com/PavPavPav1/hse-mnist-inference/actions/runs/50338764524
Нагрузочный отчёт: https://github.com/PavPavPav1/hse-mnist-inference/blob/main/LOAD-TEST.md

Образ закреплён по digest, Linux/amd64, около 82.3 МБ сжатых слоёв. Сервер не скачивает модель при старте обычного Docker-контейнера: веса уже внутри образа.

```sh
docker run --rm --cpus=4 --memory=2g -p 8080:8080 ghcr.io/pavpavpav1/hse-mnist-inference@sha256:2d940e518676890353ed75fee5e9a13412886a295daf8e1c1675978c6e9664f9
curl -fsS http://localhost:8080/v2/models/mnist
curl -fsS -H 'Content-Type: application/json' --data-binary @examples/inference.json http://localhost:8080/v2/models/mnist/infer
python3 verify.py http://localhost:8080
```

Таблица просмотрена без изменения ячеек. Оценка за ДЗ1 выставляется проверяющим после тестирования; локальные отчёты CI не заменяют результат курса.
