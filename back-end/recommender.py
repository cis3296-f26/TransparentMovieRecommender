"""Recommender system module."""

import numpy as np
import pandas as pd

BASELINE_RATING = 3.0
SHRINKAGE = 1
BASELINE_KEY = "baseline"


class CollaborativeFilter:
    """Item-based collaborative filter class."""

    def __init__(self, ratings: pd.DataFrame, min_ratings: int = 10):
        """Initialize the CollaborativeFilter class.

        Args:
            ratings (pd.DataFrame): User-movie ratings DataFrame.
            min_ratings (int): Minimum number of ratings for a movie to be considered.
        """
        self._min_ratings = min_ratings

        # Filter out movies with fewer than min_ratings
        rating_count = ratings.groupby('movieId').size() # Count the number of ratings for each movie
        valid_movies = rating_count[rating_count >= self._min_ratings].index # Get movie IDs with enough ratings
        new_ratings = ratings[ratings['movieId'].isin(valid_movies)] 

        # Create a user-movie matrix: rows are movies, columns are users, and values are ratings
        matrix = new_ratings.pivot_table(index='movieId', columns='userId', values='rating', fill_value=0)

        # Divide each row by its geometric length to normalize the movie vectors
        row_lengths = np.linalg.norm(matrix.to_numpy(), axis=1, keepdims=True) 
        self._movie_vectors = matrix / row_lengths

    def recommend(
        self,
        user_ratings: dict[int, float],
        n: int = 5,
        suppressed: list[int] | None = None,
    ) -> pd.Series:
        """Recommend movies based on user ratings.

        Args:
            user_ratings (dict[int, float]): User ratings for movies.
            n (int): Number of recommendations to return.
            suppressed (list[int] | None): Optional movie IDs to exclude from the
                prediction calculation and from the returned recommendations.

        Returns:
            pd.Series: Recommended movies with their predicted ratings.
        """
        suppressed_ids = set(suppressed or ())
        active_ratings = {
            movie_id: rating
            for movie_id, rating in user_ratings.items()
            if movie_id not in suppressed_ids
        }

        if not active_ratings:
            return pd.Series(dtype=float)

        similarities = self._similarities(list(active_ratings.keys()))

        predictions = self._weighted_sum(similarities, active_ratings)

        excluded_ids = set(user_ratings.keys()) | suppressed_ids
        predictions = predictions.drop(index=excluded_ids, errors="ignore")

        predictions = predictions.sort_values(ascending=False)

        return predictions.head(min(n, 10))

    def _similarities(self, movie_ids: list[int]) -> pd.DataFrame:
        """Compute the similarity scores between the given movies and all other movies.

        Args:
            movie_ids (list[int]): List of movie IDs to compute similarities for.

        Returns:
            pd.DataFrame: DataFrame containing similarity scores between the given movies and all other movies.
        """
        # Filter out movie IDs that are not in the movie vectors
        valid_movie_ids = [movie_id for movie_id in movie_ids if movie_id in self._movie_vectors.index]

        # Compute the dot product of the movie vectors for the valid movie IDs
        return self._movie_vectors.loc[valid_movie_ids].dot(self._movie_vectors.T)
    
    @staticmethod
    def _weighted_sum(similarities: pd.DataFrame, user_ratings: dict[int, float]) -> pd.Series:
        """Compute shrinkage-adjusted weighted average of ratings based on similarities.

        Adds a neutral 3-star baseline worth SHRINKAGE similarity to every prediction
        so movies with faint similarity evidence are pulled toward 3.0.

        Args:
            similarities (pd.DataFrame): DataFrame containing similarity scores.
            user_ratings (dict[int, float]): User ratings for movies.

        Returns:
            pd.Series: Predicted rating for each candidate movie with positive similarity.
        """
        predictions = {}

        for candidate_id in similarities.columns:
            weighted_total = 0.0
            similarity_total = 0.0

            for movie_id in similarities.index:
                similarity = similarities.loc[movie_id, candidate_id]
                weighted_total += user_ratings[movie_id] * similarity
                similarity_total += similarity

            if similarity_total > 0:
                predicted_rating = (
                    weighted_total + BASELINE_RATING * SHRINKAGE
                ) / (similarity_total + SHRINKAGE)
                predictions[candidate_id] = predicted_rating

        return pd.Series(predictions, dtype=float)
    
    def breakdown(
        self,
        user_ratings: dict[int, float],
        movie_id: int,
        suppressed: list[int] | None = None,
    ) -> pd.Series:
        """Compute how much each of the user's ratings and the neutral baseline contributed.
        
        Args:
            user_ratings (dict[int, float]): User ratings for movies.
            movie_id (int): ID of a recommended movie.
            suppressed (list[int] | None): Optional movie IDs to exclude from the breakdown.

        Returns:
            pd.Series: Weight of each rated movie that counted plus the neutral baseline
            (indexed by movie ID or BASELINE_KEY), sorted largest first. The weights add up to 1.
        """
        suppressed_ids = set(suppressed or ())
        active_ratings = {
            m: r for m, r in user_ratings.items() if m not in suppressed_ids
        }
        if not active_ratings:
            return pd.Series(dtype=float)

        # Compute similarities between the given movie and all other movies
        similarities = self._similarities([movie_id])
        if movie_id not in similarities.index:
            return pd.Series(dtype=float)

        # Filter out rated movies that are not in the movie vectors
        rated_movie_ids = [movie for movie in active_ratings if movie in similarities.columns]

        # Get the similarities for the rated movies and filter out zero similarities
        rated_similarities = similarities.loc[movie_id, rated_movie_ids]
        rated_similarities = rated_similarities[rated_similarities != 0]

        if rated_similarities.empty:
            return pd.Series(dtype=float)

        # Compute weights including the neutral baseline worth SHRINKAGE similarity
        total_similarity = rated_similarities.sum() + SHRINKAGE
        movie_weights = rated_similarities / total_similarity
        baseline_weight = SHRINKAGE / total_similarity

        all_weights = pd.Series(
            list(movie_weights.to_numpy()) + [baseline_weight],
            index=pd.Index(list(movie_weights.index) + [BASELINE_KEY], dtype=object),
            dtype=float,
        )
        return all_weights.sort_values(ascending=False)
