import os
import time
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    VectorParams,
    PointStruct,
    OptimizersConfigDiff
)
from openai import OpenAI

# ==========================================
# 0. Инициализация сервисов
# ==========================================

# Qdrant (порт 6333 из docker-compose.yml)
qdrant_client = QdrantClient("localhost", port=6333)

# vLLM-embedding (порт 8001 из docker-compose.yml)
# Используем библиотеку openai, так как vLLM эмулирует OpenAI API
embedding_client = OpenAI(
    api_key="EMPTY",  # Для локального vLLM ключ не нужен
    base_url="http://localhost:8001/v1"
)

# Название коллекции и размерность вектора
COLLECTION_NAME = "chunks"
VECTOR_SIZE = 1024  # Размерность эмбеддингов для google/embeddinggemma-300m


# ==========================================
# 1. Функция получения эмбеддинга
# ==========================================
def get_embedding(text: str) -> list[float]:
    """
    Получает векторное представление текста через vLLM-embedding.
    """
    try:
        response = embedding_client.embeddings.create(
            model="google/embeddinggemma-300m",
            input=text
        )
        return response.data[0].embedding
    except Exception as e:
        print(f"❌ Ошибка получения эмбеддинга: {e}")
        # Возвращаем нулевой вектор в случае ошибки (для тестов)
        return [0.0] * VECTOR_SIZE


# ==========================================
# 2. Тестовые данные (чанки документов)
# ==========================================
TEST_CHUNKS = [
    {
        "text": "vLLM — это высокопроизводительный сервер инференса для больших языковых моделей. Он использует технологию PagedAttention для эффективного управления памятью GPU и поддерживает квантование весов в форматах FP8 и INT8 для экономии видеопамяти.",
        "source": "vllm_manual.pdf",
        "page": 11,
        "entities": ["vLLM", "GPU", "квантование", "FP8", "INT8"]
    },
    {
        "text": "Qdrant — это векторная база данных с открытым исходным кодом, написанная на Rust. Она предоставляет удобный API для хранения, поиска и управления векторами с дополнительными payload-данными. Qdrant поддерживает гибридный поиск (dense + sparse).",
        "source": "qdrant_docs.pdf",
        "page": 15,
        "entities": ["Qdrant", "векторная база", "гибридный поиск"]
    },
    {
        "text": "Memgraph — это графовая база данных, совместимая с Cypher. Она хранит знания в виде графа: узлы (сущности) и рёбра (связи). Memgraph идеально подходит для хранения графов знаний (Knowledge Graph) и выполнения сложных графовых запросов.",
        "source": "memgraph_guide.pdf",
        "page": 19,
        "entities": ["Memgraph", "графовая база", "Cypher", "граф знаний"]
    },
    {
        "text": "Квантование моделей — это техника сжатия весов нейронной сети. Формат FP8 (8-битная плавающая точка) позволяет сократить потребление памяти GPU в 2 раза по сравнению с FP16, при минимальной потере качества генерации текста.",
        "source": "quantization_paper.pdf",
        "page": 13,
        "entities": ["квантование", "FP8", "FP16", "GPU"]
    },
    {
        "text": "Graph-RAG система объединяет векторный поиск (Qdrant) и графовый поиск (Memgraph) для улучшения качества ответов LLM. Векторная база находит семантически близкие фрагменты, а графовая база предоставляет структурированные связи между сущностями.",
        "source": "graph_rag_architecture.pdf",
        "page": 28,
        "entities": ["Graph-RAG", "Qdrant", "Memgraph", "LLM"]
    },
    {
        "text": "Docker Compose позволяет запускать несколько контейнеров как единое приложение. В архитектуре LLM-системы используются контейнеры: vllm-embedding (порт 8001), qdrant (порт 6333), memgraph (порт 7687) и memgraph-lab (порт 3000).",
        "source": "docker_setup.pdf",
        "page": 11,
        "entities": ["Docker", "vLLM", "Qdrant", "Memgraph"]
    },
    {
        "text": "Асинхронные HTTP-запросы через библиотеку aiohttp позволяют ускорить работу с LLM API в 7-10 раз. Использование async/await и Semaphore контролирует нагрузку на систему при пакетной обработке запросов.",
        "source": "async_python.pdf",
        "page": 5,
        "entities": ["aiohttp", "асинхронность", "LLM API"]
    },
    {
        "text": "Embeddings (эмбеддинги) — это векторные представления текста в многомерном пространстве. Похожие по смыслу тексты имеют близкие векторы. Эмбеддинги используются для семантического поиска, кластеризации и классификации документов.",
        "source": "embeddings_intro.pdf",
        "page": 9,
        "entities": ["эмбеддинги", "векторы", "семантический поиск"]
    }
]


# ==========================================
# 3. Создание коллекции в Qdrant
# ==========================================
def create_collection():
    """
    Создает коллекцию в Qdrant (если её еще нет).
    """
    # Проверяем, существует ли коллекция
    collections = qdrant_client.get_collections().collections
    if any(c.name == COLLECTION_NAME for c in collections):
        print(f"⚠️ Коллекция '{COLLECTION_NAME}' уже существует. Удаляем...")
        qdrant_client.delete_collection(collection_name=COLLECTION_NAME)

    # Создаем новую коллекцию
    qdrant_client.create_collection(
        collection_name=COLLECTION_NAME,
        vectors_config=VectorParams(
            size=VECTOR_SIZE,
            distance=Distance.COSINE  # Косинусное расстояние для семантического поиска
        ),
        optimizers_config=OptimizersConfigDiff(
            indexing_threshold=10000  # Отключаем оптимизацию для быстрого добавления
        )
    )
    print(f"✅ Коллекция '{COLLECTION_NAME}' создана с размерностью вектора {VECTOR_SIZE}")


# ==========================================
# 4. Загрузка чанков в Qdrant
# ==========================================
def populate_qdrant():
    """
    Заполняет Qdrant тестовыми данными с эмбеддингами.
    """
    print("=" * 60)
    print("ЗАПОЛНЕНИЕ QDRANT ТЕСТОВЫМИ ДАННЫМИ")
    print("=" * 60)

    # Шаг 1: Создаем коллекцию
    create_collection()

    # Шаг 2: Получаем эмбеддинги и загружаем точки
    points = []
    print(f"\n🔄 Получаем эмбеддинги для {len(TEST_CHUNKS)} чанков...")

    for i, chunk in enumerate(TEST_CHUNKS):
        print(f"  [{i + 1}/{len(TEST_CHUNKS)}] Обработка чанка: {chunk['text'][:50]}...")

        # Получаем вектор через vLLM-embedding
        vector = get_embedding(chunk["text"])

        # Создаем точку для Qdrant
        point = PointStruct(
            id=i,  # Уникальный ID точки
            vector=vector,
            payload={
                "text": chunk["text"],
                "source": chunk["source"],
                "page": chunk["page"],
                "entities": chunk["entities"]
            }
        )
        points.append(point)

        # Небольшая задержка, чтобы не перегружать vLLM
        time.sleep(0.1)

    # Шаг 3: Загружаем все точки в Qdrant
    print(f"\n📤 Загружаем {len(points)} точек в Qdrant...")
    qdrant_client.upsert(
        collection_name=COLLECTION_NAME,
        points=points
    )

    # Шаг 4: Проверяем результат
    collection_info = qdrant_client.get_collection(collection_name=COLLECTION_NAME)
    print(f"\n✅ Qdrant заполнен!")
    print(f"   Коллекция: {COLLECTION_NAME}")
    print(f"   Количество точек: {collection_info.points_count}")
    print(f"   Размерность вектора: {collection_info.config.params.vectors.size}")

    return len(points)


# ==========================================
# 5. Тестовый поиск в Qdrant
# ==========================================
def test_search(query: str, limit: int = 3):
    """
    Тестирует поиск в Qdrant по запросу пользователя.
    """
    print(f"\n{'=' * 60}")
    print(f"ТЕСТОВЫЙ ПОИСК: '{query}'")
    print(f"{'=' * 60}")

    # Получаем эмбеддинг запроса
    query_vector = get_embedding(query)

    # Ищем ближайшие векторы
    results = qdrant_client.search(
        collection_name=COLLECTION_NAME,
        query_vector=query_vector,
        limit=limit
    )

    print(f"\nНайдено {len(results)} результатов:")
    for i, hit in enumerate(results):
        print(f"\n  [{i + 1}] Score: {hit.score:.4f}")
        print(f"      Источник: {hit.payload['source']} (стр. {hit.payload['page']})")
        print(f"      Текст: {hit.payload['text'][:100]}...")
        print(f"      Сущности: {', '.join(hit.payload['entities'])}")

    return results


# ==========================================
#  Главный запуск
# ==========================================
if __name__ == "__main__":
    # Заполняем Qdrant тестовыми данными
    num_points = populate_qdrant()

    # Тестируем поиск
    if num_points > 0:
        test_search("Как vLLM использует GPU для квантования?")
        test_search("Что такое векторная база данных?")