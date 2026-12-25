# ДЗ1 и ДЗ2: MNIST inference, Docker, CI/CD и Kubernetes

Модель: [onnxmodelzoo/mnist-8 на Hugging Face](https://huggingface.co/onnxmodelzoo/mnist-8/tree/a19f9a8c2333de1df9b03f10f5739f468b699a1a), ревизия `a19f9a8c2333de1df9b03f10f5739f468b699a1a`, Apache 2.0. Веса 26 454 байта, SHA-256 `2f06e72de813a8635c9bc0397ac447a601bdbfa7df4bebc278723b958831c9bf`. Выполнение: `onnx.reference.ReferenceEvaluator`, CPU. PyTorch, Transformers и ONNX Runtime не требуются. Непосредственные зависимости перечислены и зафиксированы в `requirements.txt`; numpy/protobuf — зависимости ONNX.

Реализован базовый [Open Inference Protocol HTTP/JSON](https://github.com/kserve/open-inference-protocol/blob/main/specification/protocol/inference_rest.md). Бинарное расширение и gRPC не заявлены.

**Официальная проверка ДЗ2: 13/13, все проверки PASS, отправка в S3 подтверждена.** Имя и ID для второго листа таблицы: `submission/DZ2-submission.md`. Подтверждение: `reports/official-hw2/`.

Проверено [успешным CI-прогоном](https://github.com/PavPavPav1/hse-mnist-inference/actions/runs/50338764524): HTTP, Kubernetes, PVC, ConfigMap, rollout/rollback, временные credentials Redis, HPA 2 → 3 → 2. Зафиксированные результаты находятся в `reports/`. В Deployment и Job образы закреплены по digest; обе версии доступны анонимно в GHCR. Сжатые слои каждого образа занимают около 82.3 МБ.

## ДЗ1: публичный образ

```sh
docker run --rm --cpus=4 --memory=2g -p 8080:8080 \
  ghcr.io/pavpavpav1/hse-mnist-inference:hw2-v1
curl -fsS http://localhost:8080/v2/models/mnist
curl -fsS -H 'Content-Type: application/json' \
  --data-binary @examples/inference.json http://localhost:8080/v2/models/mnist/infer
python3 verify.py http://localhost:8080
```

В Docker модель включена в образ, сеть при старте не нужна. В Kubernetes `MODEL_PATH` указывает на PVC, поэтому встроенная модель не используется. Метаданные объявляют вход `image`, `FP32`, `[1,1,28,28]`, выход `scores`, `FP32`, `[1,10]`. Один запрос — одно изображение, 784 числовых пикселя в порядке строк; допустимы плоский и вложенный массивы. Для реальных изображений: grayscale, чёрный фон, светлая цифра, значения 0..255. Индекс максимального score соответствует цифре; scores — logits, не вероятности. Нулевое изображение в примере проверяет транспорт и не является примером цифры.

| Метод | Путь | Назначение |
|---|---|---|
| GET | `/v2` | Версия сервера |
| GET | `/v2/health/live` | Процесс отвечает |
| GET | `/v2/health/ready` | Модель загружена и прогрета |
| GET | `/v2/models/mnist` | Имя, версия, типы и формы тензоров |
| GET | `/v2/models/mnist/ready` | Готовность модели |
| POST | `/v2/models/mnist/infer` | Inference |

Модельные маршруты также принимают `/v2/models/mnist/versions/1/...` (для второго образа — `/versions/2/...`). При смене `MODEL_NAME` изменяются и метаданные, и маршруты. Ошибки входа: HTTP 400 с `error`, неизвестный маршрут/модель/версия: 404, неготовая модель: 503, тело более 1 MiB: 413. До загрузки модели liveness работает, readiness возвращает 503. Загрузка повторяется каждые 2 секунды, поэтому одновременный `kubectl apply -f k8s/` допустим.

Сборка и тесты:

```sh
docker build --build-arg MODEL_VERSION=1 -t mnist:1 .
docker run --rm -v "$PWD/tests:/app/tests:ro" mnist:1 python -m unittest discover -s tests -v
```

[GitHub Actions](https://github.com/PavPavPav1/hse-mnist-inference/actions) собирает версии 1 и 2, проверяет размер < 1 000 000 000 байт, негативные и случайные входы, HTTP и нагрузку. Затем разворачивает обе реплики в kind, проверяет DNS, PVC, восстановление Pod, ConfigMap, обновление/откат, Redis и HPA. Только после успешных проверок публикует образы в GHCR. Каждый образ получает также тег `<commit-sha>-v1` / `<commit-sha>-v2`. Отчёты доступны в артефакте `verification-reports`; нагрузочный отчёт — `LOAD-TEST.md`.

## ДЗ2: запуск

Требуется Kubernetes с правами cluster-admin, default StorageClass, динамическим выделением PVC и Metrics Server для HPA. Скрипт проверяет административные права через `kubectl auth can-i '*' '*' --all-namespaces`. Манифесты не создают cluster-admin привязки и не меняют настройки чужого кластера. Namespace в ресурсах не зашит: их можно применить во временном namespace курса.

```sh
bash scripts/deploy.sh inference-hw
# Или в уже созданном namespace курса:
kubectl -n "$NS" apply -f k8s/
kubectl -n "$NS" wait --for=condition=complete job/model-download --timeout=600s
kubectl -n "$NS" rollout status deployment/inference --timeout=300s
kubectl -n "$NS" port-forward service/inference 8080:8080
```

В другом терминале выполнить curl из ДЗ1. Внутрикластерный адрес — `http://inference:8080` в том же namespace, либо `http://inference.<namespace>.svc.cluster.local:8080`.

Имена ресурсов соответствуют заданию. Две реплики: requests `100m CPU / 128Mi`, limits `1 CPU / 512Mi`. `inference-config` передаёт `MODEL_NAME=mnist` и `MODEL_PATH=/models/mnist-8.onnx`. `model-download` скачивает модель с HF на `inference-data`, проверяет SHA-256 и атомарно переименовывает временный файл. Повторный запуск Job проверяет файл и не скачивает его заново. Обе реплики монтируют PVC `readOnly: true`; их перезапуск не запускает download.

PVC — ReadWriteOnce, поэтому podAffinity размещает все inference-реплики на одном узле. Это поддерживает типичные default StorageClass и не требует RWX. Развёртывание не обеспечивает отказоустойчивость при потере узла; для размещения по разным узлам нужен RWX StorageClass и снятие podAffinity. Job сохраняется после завершения для проверки логов. Для намеренной повторной загрузки: удалить Job, при необходимости файл, затем применить `k8s/job.yaml` заново.

Проверка смены имени:

```sh
kubectl -n "$NS" patch configmap inference-config --type=merge -p '{"data":{"MODEL_NAME":"digits"}}'
kubectl -n "$NS" rollout restart deployment/inference
kubectl -n "$NS" rollout status deployment/inference
# GET /v2/models/digits вернёт name=digits.
```

## Дополнительные задания

Обновление и откат (скрипт использует закреплённые digest обеих версий): `bash scripts/rollout.sh "$NS" 2`, затем `kubectl -n "$NS" rollout undo deployment/inference` и `kubectl -n "$NS" rollout status deployment/inference`. В метаданных модели `versions` меняется с `["1"]` на `["2"]` и обратно. Версия зашита в образ; ConfigMap её не переопределяет.

HPA `inference` использует CPU, min=2, max=3, target=60% от request. Уменьшение имеет окно стабилизации 60 секунд; фактическое ожидание зависит также от усреднения CPU и цикла контроллера. Полная проверка (несколько минут):

```sh
python3 scripts/check_k8s.py "$NS" --hpa
```

Скрипт рассчитан на отдельный учебный namespace: меняет ConfigMap, удаляет Pod, выполняет rollout/rollback, подключает Redis и меняет тестовые признаки. Без `--hpa` проверяет всё остальное. Установка Metrics Server для kind выполняется CI; небезопасный флаг TLS применяется исключительно к тестовому kind-кластеру.

База признаков — Redis, разворачивается вместе с основными манифестами. Инициализация тестового признака:

```sh
bash scripts/features.sh "$NS"
# Через port-forward, сравнить ответ до и после изменения признака:
curl -fsS -H 'Content-Type: application/json' --data-binary @examples/inference-features.json \
  http://localhost:8080/v2/models/mnist/infer
kubectl -n "$NS" exec deployment/inference-features -- sh -c \
  'REDISCLI_AUTH="$REDIS_PASSWORD" redis-cli SET mnist:demo:bias 0.5'
# Повторить тот же curl: scores изменятся.
```

Параметр `parameters.feature_key=demo` вызывает авторизованный GET `mnist:demo:bias`; значение прибавляется к пикселям до запуска сети. Отсутствующий ключ эквивалентен 0. Обычные запросы без параметра не обращаются к Redis. Учётные данные `REDIS_USERNAME` и `REDIS_PASSWORD` поступают в оба Deployment из Secret `inference-db`. В примере пароль учебный; проверяющий может заменить Secret временными данными и перезапустить оба Deployment. Redis — тестовый, без сохранения данных. Неверная авторизация/недоступность базы дают 503 для запросов с `feature_key`.

Параметры сдачи находятся в `check.yaml`, приведённом к формату программы преподавателя: `transport`, `port`, `request`, `container`, `updateImage`, `hpa`, `db`. Файл записан как JSON (это допустимый YAML). Образы ДЗ2 поддерживают Linux/amd64 и Linux/arm64; их digest закреплены в манифестах. Для ДЗ1 сохраняется прежняя ссылка из `submission/DZ1-row-B22-E22.tsv`.

Программа преподавателя сравнивает ожидаемые числовые выходы базы точно. Из-за различий FP32 на разных CPU перед новым прогоном нужно пересчитать эталоны для архитектуры узлов кластера:

```sh
python3 scripts/prepare_hw2_check.py --platform linux/arm64
# Для amd64-кластера вместо этого: --platform linux/amd64
# Исполняемый файл проверки скачивается отдельно из материалов курса.
/path/to/hw2 -manifests -no-upload  # полный локальный прогон без отправки
/path/to/hw2 -manifests             # проверка с официальной отправкой отчёта
```

Скрипт расчёта эталонов запускает закреплённый образ и рассчитывает ответы модели на нулевое изображение и на изображение после прибавления признака 0.5. Он не меняет веса, проверяющий файл или отчёты. В репозитории сохранены эталоны для ARM64, на котором выполнялась официальная проверка.

Для второго листа таблицы нужны поля `user` и `run` из успешно отправленного отчёта, а не адрес образа. Данные подтверждённого прогона сохраняются в `submission/DZ2-submission.md`. Все ресурсы, включая Secret и тестовый Redis, находятся непосредственно в `k8s/` и применяются одной командой.
