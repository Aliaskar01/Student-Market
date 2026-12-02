import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertCircle, CheckCircle2, Info } from 'lucide-react';
import ProductCard from '../components/ProductCard';
import { ApiError, apiFetch } from '../lib/api';
import type { Listing } from '../types';

export default function FavoritesPage() {
  const [favorites, setFavorites] = useState<Listing[]>([]);
  const [pendingRemovalIds, setPendingRemovalIds] = useState<Set<number>>(new Set());
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  const loadFavorites = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await apiFetch<Listing[]>('/api/favorites');
      setFavorites(data);
      setPendingRemovalIds(new Set());
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : 'Unable to load saved items. Please try again.'
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadFavorites();
  }, [loadFavorites]);

  const handleToggleFavorite = (listingId: number) => {
    if (saving) return;
    setError(null);
    setSuccessMessage(null);
    setPendingRemovalIds((prev) => {
      const next = new Set(prev);
      if (next.has(listingId)) {
        next.delete(listingId);
      } else {
        next.add(listingId);
      }
      return next;
    });
  };

  const handleDiscardChanges = () => {
    if (saving) return;
    setPendingRemovalIds(new Set());
    setError(null);
  };

  const handleSaveChanges = async () => {
    if (pendingRemovalIds.size === 0 || saving) return;
    setSaving(true);
    setError(null);
    setSuccessMessage(null);

    const idsToDelete = Array.from(pendingRemovalIds);
    const results = await Promise.allSettled(
      idsToDelete.map(async (listingId) => {
        await apiFetch(`/api/favorites/${listingId}`, { method: 'DELETE' });
        return listingId;
      })
    );

    const deletedIds = new Set<number>();
    let failedCount = 0;
    for (const res of results) {
      if (res.status === 'fulfilled') {
        deletedIds.add(res.value);
      } else {
        failedCount += 1;
      }
    }

    if (deletedIds.size > 0) {
      setFavorites((prev) => prev.filter((item) => !deletedIds.has(item.listing_id)));
      setPendingRemovalIds((prev) => {
        const next = new Set(prev);
        for (const id of deletedIds) {
          next.delete(id);
        }
        return next;
      });
    }

    if (failedCount > 0) {
      setError(
        failedCount === idsToDelete.length
          ? 'Could not update saved items. Please try again.'
          : `${failedCount} item${failedCount === 1 ? '' : 's'} could not be removed. Please try again.`
      );
    } else {
      setSuccessMessage(
        deletedIds.size === 1
          ? 'Removed 1 item from saved items.'
          : `Removed ${deletedIds.size} items from saved items.`
      );
    }

    setSaving(false);
  };

  const pendingCount = pendingRemovalIds.size;
  const hasPendingChanges = pendingCount > 0;

  return (
    <div className="max-w-5xl mx-auto py-8 sm:py-10">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 mb-6 sm:mb-8">
        <div>
          <h1 className="text-2xl sm:text-3xl font-bold text-gray-900 mb-2">Saved items</h1>
          <p className="text-sm text-gray-500">
            Listings you bookmarked to check back on later.
          </p>
        </div>

        {!loading && favorites.length > 0 && (
          <div className="flex items-center gap-3 self-start sm:self-auto">
            {hasPendingChanges && (
              <button
                type="button"
                disabled={saving}
                onClick={handleDiscardChanges}
                className="px-4 py-2.5 rounded-xl text-sm font-bold text-gray-700 bg-white border border-gray-200 hover:bg-gray-50 disabled:opacity-50 transition-colors"
              >
                Reset
              </button>
            )}
            <button
              type="button"
              disabled={!hasPendingChanges || saving}
              onClick={handleSaveChanges}
              className="px-5 py-2.5 rounded-xl text-sm font-bold text-white bg-blue-600 hover:bg-blue-700 disabled:bg-gray-200 disabled:text-gray-400 disabled:cursor-not-allowed transition-colors shadow-sm"
            >
              {saving
                ? 'Saving...'
                : hasPendingChanges
                ? `Save changes (${pendingCount})`
                : 'Save changes'}
            </button>
          </div>
        )}
      </div>

      {error && (
        <div
          role="alert"
          className="mb-6 p-4 rounded-xl bg-red-50 border border-red-200 text-red-700 text-sm flex items-center justify-between gap-3"
        >
          <div className="flex items-start gap-2.5">
            <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" />
            <span>{error}</span>
          </div>
          {favorites.length === 0 && (
            <button
              type="button"
              onClick={loadFavorites}
              className="px-3 py-1.5 bg-white border border-red-200 rounded-lg font-bold text-xs hover:bg-red-100 shrink-0"
            >
              Retry
            </button>
          )}
        </div>
      )}

      {successMessage && (
        <div className="mb-6 p-4 rounded-xl bg-green-50 border border-green-200 text-green-700 text-sm flex items-start gap-2.5">
          <CheckCircle2 className="w-4 h-4 mt-0.5 shrink-0" />
          <span>{successMessage}</span>
        </div>
      )}

      {hasPendingChanges && (
        <div className="mb-6 p-4 rounded-xl bg-amber-50 border border-amber-200 text-amber-900 text-sm flex items-start gap-2.5">
          <Info className="w-4 h-4 mt-0.5 shrink-0 text-amber-700" />
          <span>
            {pendingCount} {pendingCount === 1 ? 'item' : 'items'} marked for removal. Click{' '}
            <strong>Save changes</strong> to confirm, or click the heart icon again to keep{' '}
            {pendingCount === 1 ? 'it' : 'them'}.
          </span>
        </div>
      )}

      {loading ? (
        <div className="py-12 text-center text-gray-500 text-sm">Loading saved items...</div>
      ) : favorites.length === 0 && !error ? (
        <div className="bg-white rounded-2xl border border-gray-100 p-12 text-center flex flex-col items-center gap-3">
          <p className="text-gray-500 font-medium">You haven't saved any items yet.</p>
          <Link
            to="/"
            className="px-5 py-2.5 bg-blue-600 hover:bg-blue-700 text-white text-sm font-bold rounded-xl"
          >
            Browse marketplace
          </Link>
        </div>
      ) : favorites.length > 0 ? (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-5 sm:gap-6">
            {favorites.map((item, idx) => {
              const isPendingRemoval = pendingRemovalIds.has(item.listing_id);
              const displayProduct = isPendingRemoval
                ? { ...item, is_favorited: false }
                : item;

              return (
                <ProductCard
                  key={item.listing_id}
                  product={displayProduct}
                  index={idx}
                  pendingRemoval={isPendingRemoval}
                  onToggleFavorite={() => handleToggleFavorite(item.listing_id)}
                />
              );
            })}
          </div>

          {hasPendingChanges && (
            <div className="sm:hidden sticky bottom-4 z-20 mt-6 bg-white/95 backdrop-blur-sm border border-amber-200 shadow-lg rounded-2xl p-3.5 flex items-center justify-between gap-3">
              <span className="text-xs font-semibold text-gray-700">
                {pendingCount} marked for removal
              </span>
              <div className="flex items-center gap-2 shrink-0">
                <button
                  type="button"
                  disabled={saving}
                  onClick={handleDiscardChanges}
                  className="px-3 py-2 rounded-xl text-xs font-bold text-gray-700 bg-white border border-gray-200 hover:bg-gray-50 disabled:opacity-50"
                >
                  Reset
                </button>
                <button
                  type="button"
                  disabled={saving}
                  onClick={handleSaveChanges}
                  className="px-4 py-2 rounded-xl text-xs font-bold text-white bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400"
                >
                  {saving ? 'Saving...' : `Save (${pendingCount})`}
                </button>
              </div>
            </div>
          )}
        </>
      ) : null}
    </div>
  );
}
