# Классификация рукописных цифр по KServe V2

Сервис запускает свёрточную сеть [ONNX Model Zoo MNIST-8 на Hugging Face](https://huggingface.co/onnxmodelzoo/mnist-8/tree/a19f9a8c2333de1df9b03f10f5739f468b699a1a) через ONNX ReferenceEvaluator. Веса включены в образ. SHA-256 файла модели — `2f06e72de813a8635c9bc0397ac447a601bdbfa7df4bebc278723b958831c9bf`. Лицензия модели — Apache 2.0.

```sh
docker run --rm --cpus=4 --memory=2g -p 8080:8080 ttl.sh/hse-mnist-9462cb5e81:24h
```

Публичный тег ttl.sh действует 24 часа после публикации. Для проверки после истечения срока доступен тот же Linux/amd64-образ в [GitHub Releases](https://github.com/PavPavPav1/hse-mnist-inference/releases/tag/v1.0.0).

```sh
curl -fLO https://github.com/PavPavPav1/hse-mnist-inference/releases/download/v1.0.0/hse-mnist-linux-amd64.tar.gz
docker load -i hse-mnist-linux-amd64.tar.gz
docker run --rm -p 8080:8080 hse-mnist-amd64
```

Сборка из исходников — `docker build -t mnist .`. Проверка запущенного сервиса — `python3 verify.py http://localhost:8080`.

| Метод | Путь | Назначение |
|---|---|---|
| GET | /v2 | Метаданные сервера |
| GET | /v2/health/live, /v2/health/ready | Проверки состояния |
| GET | /v2/models/mnist | Метаданные модели и сигнатуры тензоров |
| GET | /v2/models/mnist/ready | Готовность модели |
| POST | /v2/models/mnist/infer | Распознавание цифры |

Все три маршрута модели принимают также префикс `/v2/models/mnist/versions/1`. Вход `image` — FP32 формы `[1,1,28,28]`, одно изображение в оттенках серого. Выход `scores` — десять оценок FP32 формы `[1,10]`. Индекс максимума соответствует цифре от 0 до 9. Данные передаются в порядке строк. Реализован базовый [HTTP/JSON-контракт KServe](https://github.com/kserve/open-inference-protocol/blob/main/specification/protocol/inference_rest.md).

Файл пайплайна для GitHub Actions собирает образ Linux/amd64 и проверяет его размер, готовность и предсказания. После успешной проверки ветки main публикует тот же образ в GHCR под тегами latest и SHA коммита.
