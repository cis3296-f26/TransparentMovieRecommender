import numpy as np
import pandas as pd
import pytest
from recommender import BASELINE_KEY, BASELINE_RATING, SHRINKAGE, CollaborativeFilter

TEST_RATINGS = pd.DataFrame([(1, 10, 5.0), (2, 10, 3.0), (1, 20, 3.0), (2, 20, 5.0), (1, 30, 4.0)],
                               columns=["userId", "movieId", "rating"])

def test_init_cutoff_filtering():
    """Test that movies with fewer than min_ratings are filtered out."""
    cf = CollaborativeFilter(TEST_RATINGS, min_ratings=2)
    assert list(cf._movie_vectors.index) == [10, 20], "Movies 10 and 20 have 2 ratings each; 30 has only 1."

def test_init_matrix_shape():
    """Test that the movie-user matrix has the correct shape and orientation."""
    cf = CollaborativeFilter(TEST_RATINGS, min_ratings=1)
    assert list(cf._movie_vectors.index) == [10, 20, 30], "Rows should be movies."
    assert list(cf._movie_vectors.columns) == [1, 2], "Columns should be users."

def test_init_normalization():
    """Test that the movie vectors are normalized to have magnitude 1."""
    cf = CollaborativeFilter(TEST_RATINGS, min_ratings=1)
    norms = np.linalg.norm(cf._movie_vectors.to_numpy(), axis=1)
    assert norms == pytest.approx(1), "All movie vectors should have magnitude 1."

def test_init_movie_vectors_are_correct():
    """Test that the movie vectors are correctly normalized."""
    cf = CollaborativeFilter(TEST_RATINGS, min_ratings=1)
    norm = np.sqrt(5**2 + 3**2)
    assert cf._movie_vectors.loc[10, 1] == pytest.approx(5 / norm), "Movie 10's entry for user 1 is incorrect."
    assert cf._movie_vectors.loc[10, 2] == pytest.approx(3 / norm), "Movie 10's entry for user 2 is incorrect."

def test_similarity_to_itself_is_1(): 
    """Test that the similarity of a movie to itself is 1."""
    cf = CollaborativeFilter(TEST_RATINGS, min_ratings=1)
    similarities = cf._similarities([10])
    assert similarities.loc[10, 10] == pytest.approx(1), "A movie's similarity to itself should be 1."

def test_similarities_are_between_0_and_1():
    """Test that similarity scores are between 0 and 1."""
    cf = CollaborativeFilter(TEST_RATINGS, min_ratings=1)
    similarities = cf._similarities([10, 20])
    assert (similarities.to_numpy() >= 0).all() and (similarities.to_numpy() <= 1 + 1e-9).all(), "All similarity scores should be between 0 and 1."

def test_similarities_matches_hand_worked_example():
    """Test that the similarity scores match a hand-worked example."""
    cf = CollaborativeFilter(TEST_RATINGS, min_ratings=1)
    similarities = cf._similarities([10, 20])
    expected_similarity = (5*3 + 3*5) / (np.sqrt(5**2 + 3**2) * np.sqrt(3**2 + 5**2))
    assert similarities.loc[10, 20] == pytest.approx(expected_similarity), "Movies 10 and 20 should have similarity 30/34."

def test_similarities_movies_not_in_matrix_are_skipped():
    """Test that movies not in the matrix are skipped when computing similarities."""
    cf = CollaborativeFilter(TEST_RATINGS, min_ratings=1)
    similarities = cf._similarities([10, 20, 999])  
    assert list(cf._similarities([10, 20, 999]).index) == [10, 20], "Movie 999 should be skipped as it is not in the movie vectors."

def test_similarities_one_row_per_requested_movie():
    """Test that the resulting DataFrame has one row per requested movie and one column per movie in the matrix."""
    cf = CollaborativeFilter(TEST_RATINGS, min_ratings=1)
    similarities = cf._similarities([10, 20])
    assert list(similarities.index) == [10, 20], "The resulting DataFrame should have one row per requested movie."
    assert list(similarities.columns) == [10, 20, 30], "The resulting DataFrame should have one column per movie in the matrix." 

def test_breakdown_matches_hand_worked_example(): 
    """Test that the breakdown matches a hand-worked example including shrinkage baseline."""
    cf = CollaborativeFilter(TEST_RATINGS, min_ratings=1)
    breakdown = cf.breakdown({10: 4.0, 20: 2.5}, 30)
    sim_10 = 5 / np.sqrt(34)
    sim_20 = 3 / np.sqrt(34)
    total = sim_10 + sim_20 + SHRINKAGE
    assert breakdown[10] == pytest.approx(sim_10 / total), "Movie 10 weight should include shrinkage in denominator."
    assert breakdown[20] == pytest.approx(sim_20 / total), "Movie 20 weight should include shrinkage in denominator."
    assert breakdown[BASELINE_KEY] == pytest.approx(SHRINKAGE / total), "Baseline weight should be SHRINKAGE / total."

def test_breakdown_weights_add_up_to_1(): 
    """Test that the weights in the breakdown (including baseline) add up to 1."""
    cf = CollaborativeFilter(TEST_RATINGS, min_ratings=1)
    breakdown = cf.breakdown({10: 4.0, 20: 2.5}, 30)
    assert breakdown.sum() == pytest.approx(1), "The weights in the breakdown should add up to 1."

def test_breakdown_weighted_ratings_match_prediction():
    """Test that weight * rating across the breakdown (including baseline) totals the predicted rating."""
    cf = CollaborativeFilter(TEST_RATINGS, min_ratings=1)
    user_ratings = {10: 4.0, 20: 2.5}
    prediction = cf.recommend(user_ratings)[30]
    breakdown = cf.breakdown(user_ratings, 30)
    reconstructed = sum(
        weight * (BASELINE_RATING if key == BASELINE_KEY else user_ratings[key])
        for key, weight in breakdown.items()
    )
    assert reconstructed == pytest.approx(prediction), "Breakdown weight * rating should equal the predicted rating."

def test_breakdown_is_sorted_largest_first(): 
    """Test that the breakdown is sorted with the largest contribution first."""
    cf = CollaborativeFilter(TEST_RATINGS, min_ratings=1)
    breakdown = cf.breakdown({20: 2.5, 10: 4.0}, 30)
    assert list(breakdown.index) == [BASELINE_KEY, 10, 20], "The breakdown should be sorted with the largest contribution first."

def test_breakdown_leaves_out_movies_not_in_matrix(): 
    """Test that the breakdown leaves out movies not in the movie vectors."""
    cf = CollaborativeFilter(TEST_RATINGS, min_ratings=1)
    breakdown = cf.breakdown({10: 4.0, 20: 2.5, 999: 5.0}, 30)
    assert list(breakdown.index) == [BASELINE_KEY, 10, 20], "Movie 999 should be left out of the breakdown as it is not in the movie vectors."

def test_breakdown_leaves_out_movies_with_no_similarity(): 
    """Test that the breakdown leaves out movies with no similarity to the target movie."""
    ratings = pd.concat([TEST_RATINGS, pd.DataFrame([(3, 40, 5.0)], columns=["userId", "movieId", "rating"])])
    cf = CollaborativeFilter(ratings, min_ratings=1)
    breakdown = cf.breakdown({10: 4.0, 20: 2.5, 40: 5.0}, 30)
    assert list(breakdown.index) == [BASELINE_KEY, 10, 20], "Movie 40 should be left out of the breakdown as it has no similarity to movie 30."

# Extra rating so two recommendations have different scores: user 2 gives movie 40 a 4.0
SORT_RATINGS = pd.concat([TEST_RATINGS, pd.DataFrame([(2, 40, 4.0)], columns=["userId", "movieId", "rating"])])

# Test that a movie the user already rated is never recommended back.
def test_recommend_leaves_out_rated_movies():
    cf = CollaborativeFilter(TEST_RATINGS, min_ratings=1)
    assert 10 not in cf.recommend({10: 4.0}).index, "Movie 10 was already rated, so it should not be recommended."

# Test that the predicted rating matches a hand-worked example with shrinkage.
def test_recommend_matches_hand_worked_example():
    cf = CollaborativeFilter(TEST_RATINGS, min_ratings=1)
    predictions = cf.recommend({10: 4.0, 20: 2.5})
    sim_10 = 5 / np.sqrt(34)
    sim_20 = 3 / np.sqrt(34)
    expected = (4.0 * sim_10 + 2.5 * sim_20 + BASELINE_RATING * SHRINKAGE) / (sim_10 + sim_20 + SHRINKAGE)
    assert predictions[30] == pytest.approx(expected), "Movie 30 should reflect shrinkage toward the 3.0 baseline."

# Test that a movie with faint similarity no longer outranks one with strong similarity.
def test_recommend_strong_similarity_outranks_faint_similarity():
    rows = []
    # Core users co-rate movies 1, 2, 3, 4, and strong candidate 100
    for u in range(1, 11):
        for m in [1, 2, 3, 4, 100]:
            rows.append((u, m, 4.0))
    # Faint candidate 200 shares only one weak overlap with movie 1 (rated 5.0 by user)
    rows.append((100, 1, 1.0))
    rows.append((100, 200, 1.0))
    for u in range(101, 121):
        rows.append((u, 200, 5.0))

    ratings = pd.DataFrame(rows, columns=["userId", "movieId", "rating"])
    cf = CollaborativeFilter(ratings, min_ratings=2)
    predictions = cf.recommend({1: 5.0, 2: 4.5, 3: 4.5, 4: 4.0}, n=10)
    assert predictions[100] > predictions[200], "Strong-similarity movie should outrank faint-similarity movie."
    assert predictions.index[0] == 100, "Strong-similarity movie should be ranked first."

# Test that recommendations are sorted highest predicted rating first.
def test_recommend_sorted_highest_first():
    cf = CollaborativeFilter(SORT_RATINGS, min_ratings=1)
    predictions = cf.recommend({10: 1.0, 20: 5.0})
    assert list(predictions.index) == [40, 30], "Movie 40 (~3.29) should come before movie 30 (~2.71)."

# Test that n limits how many recommendations come back.
def test_recommend_stops_at_n():
    cf = CollaborativeFilter(TEST_RATINGS, min_ratings=1)
    assert len(cf.recommend({10: 4.0}, n=1)) == 1, "Only 1 recommendation should come back when n=1."

# Test that empty input or only unknown movies returns nothing instead of crashing.
def test_recommend_empty_or_unknown_returns_nothing():
    cf = CollaborativeFilter(TEST_RATINGS, min_ratings=1)
    assert cf.recommend({}).empty, "No ratings should give no recommendations."
    assert cf.recommend({999: 5.0}).empty, "Only an unknown movie should give no recommendations."

# Tests for suppressed ratings in recommend() and breakdown()
def test_recommend_excludes_suppressed_from_weighted_sum():
    """Suppressed ratings should be left out of the weighted sum."""
    cf = CollaborativeFilter(TEST_RATINGS, min_ratings=1)
    predictions = cf.recommend({10: 4.0, 20: 2.5}, suppressed=[20])
    sim_10 = 5 / np.sqrt(34)
    expected = (4.0 * sim_10 + BASELINE_RATING * SHRINKAGE) / (sim_10 + SHRINKAGE)
    assert predictions[30] == pytest.approx(expected), "Suppressed movie 20 should not affect movie 30's prediction."

def test_breakdown_excludes_suppressed_ratings():
    """Suppressed ratings should be left out of the breakdown and remaining weights + baseline should still add up."""
    cf = CollaborativeFilter(TEST_RATINGS, min_ratings=1)
    user_ratings = {10: 4.0, 20: 2.5}
    predictions = cf.recommend(user_ratings, suppressed=[20])
    breakdown = cf.breakdown(user_ratings, 30, suppressed=[20])
    assert 20 not in breakdown.index, "Suppressed movie 20 should not appear in the breakdown."
    assert list(breakdown.index) == [BASELINE_KEY, 10], "Only baseline and unsuppressed movie 10 should remain."
    assert breakdown.sum() == pytest.approx(1.0), "Breakdown weights should still sum to 1."
    reconstructed = sum(
        weight * (BASELINE_RATING if key == BASELINE_KEY else user_ratings[key])
        for key, weight in breakdown.items()
    )
    assert reconstructed == pytest.approx(predictions[30]), "Breakdown weight * rating should match the suppressed prediction."

def test_recommend_never_returns_suppressed_movies():
    """Suppressed movies (whether rated or unrated) should never be returned as recommendations."""
    cf = CollaborativeFilter(SORT_RATINGS, min_ratings=1)
    # Movie 20 is rated and suppressed -> must stay out of recommendations
    recs_with_rated_suppressed = cf.recommend({10: 4.0, 20: 2.5}, suppressed=[20])
    assert 20 not in recs_with_rated_suppressed.index, "Suppressed rated movie 20 should not be recommended."
    assert 10 not in recs_with_rated_suppressed.index, "Already rated movie 10 should not be recommended."
    # Movie 30 is unrated and suppressed -> must also stay out of recommendations
    recs_with_unrated_suppressed = cf.recommend({10: 4.0, 20: 2.5}, suppressed=[30])
    assert 30 not in recs_with_unrated_suppressed.index, "Suppressed candidate movie 30 should not be recommended."
    assert 40 in recs_with_unrated_suppressed.index, "Unsuppressed candidate movie 40 should still be recommended."

def test_suppressing_all_ratings_returns_empty():
    """Suppressing every rating should return an empty Series for both recommend() and breakdown()."""
    cf = CollaborativeFilter(TEST_RATINGS, min_ratings=1)
    assert cf.recommend({10: 4.0, 20: 2.5}, suppressed=[10, 20]).empty, "Suppressing all ratings should return no recommendations."
    assert cf.breakdown({10: 4.0, 20: 2.5}, 30, suppressed=[10, 20]).empty, "Suppressing all ratings should return an empty breakdown."
