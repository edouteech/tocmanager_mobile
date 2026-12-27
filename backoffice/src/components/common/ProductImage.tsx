import React, { useState } from 'react';
import { Package } from 'lucide-react';

interface ProductImageProps {
  src?: string | null;
  alt: string;
  className: string;
  fallbackClassName?: string;
  iconClassName?: string;
  hideFallback?: boolean;
}

export const resolveMediaUrl = (val?: string | null): string | null => {
  if (!val || !val.trim()) {
    return null;
  }
  if (val.startsWith('http://') || val.startsWith('https://') || val.startsWith('data:')) {
    return val;
  }
  const apiUrl = import.meta.env.VITE_API_URL as string | undefined;
  if (val.startsWith('/') && apiUrl && apiUrl.startsWith('http')) {
    try {
      return `${new URL(apiUrl).origin}${val}`;
    } catch {
      return val;
    }
  }
  return val;
};

export const ProductImage: React.FC<ProductImageProps> = ({
  src,
  alt,
  className,
  fallbackClassName,
  iconClassName,
  hideFallback = false,
}) => {
  const [failedSrc, setFailedSrc] = useState<string | null>(null);
  const resolvedSrc = resolveMediaUrl(src);

  if (!resolvedSrc || failedSrc === resolvedSrc) {
    if (hideFallback) {
      return null;
    }
    return (
      <div
        data-testid="product-image-fallback"
        aria-label={alt}
        className={fallbackClassName}
      >
        <Package className={iconClassName || 'w-4 h-4'} />
      </div>
    );
  }

  return (
    <img
      src={resolvedSrc}
      alt={alt}
      className={className}
      onError={() => setFailedSrc(resolvedSrc)}
    />
  );
};
