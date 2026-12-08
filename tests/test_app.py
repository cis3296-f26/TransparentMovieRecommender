import pytest
from app import app, movies
from recommender import BASELINE_RATING

RATINGS = {20: 2.5, 10: 4.0}

def test_recommendations_endpoint():
    """Test that the /recommendations endpoint returns a successful response and includes recommendations."""
    with app.test_client() as client:
        response = client.post("/recommendations", json={"ratings": RATINGS})
        assert response.status_code == 200, "Request to /recommendations should succeed."
        assert response.get_json()["recommendations"], "Response should include recommendations."

def test_recommendations_include_breakdown():
    """Test that each recommendation includes a 'breakdown' key in the response."""
    with app.test_client() as client:
        response = client.post("/recommendations", json={"ratings": RATINGS})
        for recommendation in response.get_json()["recommendations"]:
            assert recommendation["breakdown"], "Each recommendation should include a breakdown of contributing movies."

def test_recommendations_breakdown_contents():
    """Test that each breakdown includes the rated movies and neutral baseline, weights total 1, and weight * rating totals predicted_rating."""
    with app.test_client() as client:
        response = client.post("/recommendations", json={"ratings": RATINGS})
        for recommendation in response.get_json()["recommendations"]:
            breakdown = recommendation["breakdown"]
            baseline_items = [item for item in breakdown if item["movieId"] is None]
            assert len(baseline_items) == 1, "Breakdown should include exactly one neutral baseline entry."

            for item in breakdown:
                if item["movieId"] is None:
                    assert item["title"] == "Neutral baseline", "Baseline entry should have the expected title."
                    assert item["rating"] == BASELINE_RATING, "Baseline entry should have the neutral 3.0 rating."
                else:
                    assert item["movieId"] in RATINGS, "Breakdown should only include movies that were rated by the user."
                    assert item["title"] == movies.title(item["movieId"]), "Breakdown should include the correct title for the rated movie."
                    assert item["rating"] == RATINGS[item["movieId"]], "Breakdown should include the correct rating for the rated movie."

            total_weight = sum(item["weight"] for item in breakdown)
            assert total_weight == pytest.approx(1.0), "Breakdown weights (including baseline) should sum to 1."

            weighted_ratings = sum(item["weight"] * item["rating"] for item in breakdown)
            assert weighted_ratings == pytest.approx(recommendation["predicted_rating"]), "Weighted ratings should sum to the predicted rating."
