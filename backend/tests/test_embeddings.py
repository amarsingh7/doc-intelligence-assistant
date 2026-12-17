import numpy as np


def test_vectors_have_model_dimension_and_unit_length(embedder):
    vectors = embedder.embed(["bees", "honey yield per hive"])

    assert embedder.dimension == 384  # must match vector(384) in app/schema.sql
    assert vectors.shape == (2, 384)
    assert np.allclose(np.linalg.norm(vectors, axis=1), 1.0, atol=1e-5)


def test_similar_meaning_scores_higher_than_unrelated(embedder):
    question, related, unrelated = embedder.embed([
        "How much honey does a hive make?",
        "Honey output averaged 14.2 kilograms per hive per season.",
        "Customer churn fell from 6.1 percent to 4.8 percent.",
    ])

    assert question @ related > question @ unrelated  # dot product = cosine similarity
