import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Heart, Image as ImageIcon, MessageCircle } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { apiFetch, resolveMediaUrl } from '../lib/api';
import type { ChatStartResponse, Listing } from '../types';

const pastelColors = ['bg-blue-100', 'bg-green-100', 'bg-orange-100', 'bg-purple-100'];

export default function ProductCard({
  product,
  index,
  onToggleFavorite,
  pendingRemoval = false,
}: {
  product: Listing;
  index: number;
  onToggleFavorite?: (listingId: number, currentlyFavorited: boolean) => void;
  pendingRemoval?: boolean;
}) {
  const navigate = useNavigate();
  const { user, isAuthenticated } = useAuth();
  const [openingChat, setOpeningChat] = useState(false);

  const fallbackColor = pastelColors[index % pastelColors.length];
  const primaryPhotoUrl =
    product.photos && product.photos.length > 0
      ? resolveMediaUrl(product.photos[0].image_reference)
      : null;

  const isOwner = user?.student_id === product.seller_id;

  const handleFavClick = (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    onToggleFavorite?.(product.listing_id, product.is_favorited);
  };

  const handleChatClick = async (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (!isAuthenticated) {
      navigate('/login', { state: { from: `/product/${product.listing_id}` } });
      return;
    }
    if (openingChat) return;
    setOpeningChat(true);
    try {
      const res = await apiFetch<ChatStartResponse>('/api/chats/start', {
        method: 'POST',
        body: JSON.stringify({
          seller_id: product.seller_id,
          listing_id: product.listing_id,
        }),
      });
      navigate(
        `/chats?conversation=${res.conversation_id}&listing=${product.listing_id}`
      );
    } catch {
      navigate(`/product/${product.listing_id}`);
    } finally {
      setOpeningChat(false);
    }
  };

  return (
    <Link
      to={`/product/${product.listing_id}`}
      className={`flex flex-col gap-3 p-4 border rounded-2xl transition-all hover:shadow-md hover:-translate-y-0.5 cursor-pointer group ${
        pendingRemoval
          ? 'bg-amber-50/40 border-amber-200 opacity-80'
          : 'bg-white border-gray-100'
      }`}
    >
      {/* Product Photo or Pastel Placeholder */}
      <div
        className={`relative w-full aspect-[4/3] rounded-xl ${fallbackColor} flex items-center justify-center overflow-hidden`}
      >
        {primaryPhotoUrl ? (
          <img
            src={primaryPhotoUrl}
            alt={product.title}
            loading="lazy"
            className="w-full h-full object-cover group-hover:scale-[1.02] transition-transform duration-200"
          />
        ) : (
          <ImageIcon className="w-8 h-8 text-gray-500/40" />
        )}

        {pendingRemoval && (
          <span className="absolute top-2.5 left-2.5 px-2.5 py-1 rounded-full bg-amber-100/95 text-amber-800 text-[11px] font-bold shadow-xs backdrop-blur-sm">
            Pending removal
          </span>
        )}

        {onToggleFavorite && (
          <button
            type="button"
            onClick={handleFavClick}
            aria-label={product.is_favorited ? 'Remove from saved' : 'Save listing'}
            className={`absolute top-2.5 right-2.5 p-2 rounded-full shadow-sm backdrop-blur-sm transition-colors ${
              product.is_favorited
                ? 'bg-red-50 text-red-600'
                : 'bg-white/90 text-gray-500 hover:text-red-500'
            }`}
          >
            <Heart className={`w-4 h-4 ${product.is_favorited ? 'fill-current' : ''}`} />
          </button>
        )}
      </div>

      {/* Details */}
      <div className="flex flex-col flex-1">
        <h3 className="font-semibold text-gray-900 text-sm line-clamp-1">
          {product.title}
        </h3>
        <span className="font-bold text-lg text-gray-900 mt-1">
          {Number(product.price).toLocaleString('ru-RU')} ₸
        </span>
        <span className="text-xs text-gray-500 mt-1 font-medium line-clamp-1">
          {product.category_name} · {product.condition || 'Not specified'}
        </span>

        {/* Seller + Direct Chat Trigger */}
        <div className="mt-2.5 pt-2.5 border-t border-gray-100 flex items-center justify-between gap-2">
          <span className="text-xs text-gray-500 truncate">
            {product.seller.full_name}
          </span>
          {!isOwner && (
            <button
              type="button"
              disabled={openingChat}
              onClick={handleChatClick}
              title={`Message ${product.seller.full_name}`}
              aria-label={`Message ${product.seller.full_name}`}
              className="inline-flex items-center gap-1 px-2 py-1 rounded-lg text-xs font-semibold text-blue-600 hover:bg-blue-50 transition-colors shrink-0"
            >
              <MessageCircle className="w-3.5 h-3.5" />
              <span>Chat</span>
            </button>
          )}
        </div>
      </div>
    </Link>
  );
}
