import { describe, it, expect } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { ProductImage } from '../components/common/ProductImage';

describe('ProductImage', () => {
  it('renders img when a valid src is provided', () => {
    render(
      <ProductImage
        src="https://example.com/product.png"
        alt="Produit test"
        className="w-10 h-10"
        fallbackClassName="w-10 h-10"
      />
    );

    const img = screen.getByRole('img', { name: 'Produit test' });
    expect(img).toHaveAttribute('src', 'https://example.com/product.png');
    expect(screen.queryByTestId('product-image-fallback')).not.toBeInTheDocument();
  });

  it('renders fallback when src is null or empty', () => {
    const { rerender } = render(
      <ProductImage src={null} alt="Produit vide" className="w-10 h-10" fallbackClassName="w-10 h-10" />
    );

    expect(screen.getByTestId('product-image-fallback')).toBeInTheDocument();
    expect(screen.queryByRole('img')).not.toBeInTheDocument();

    rerender(
      <ProductImage src="   " alt="Produit vide" className="w-10 h-10" fallbackClassName="w-10 h-10" />
    );

    expect(screen.getByTestId('product-image-fallback')).toBeInTheDocument();
  });

  it('switches to fallback on image error and retries when src changes', () => {
    const { rerender } = render(
      <ProductImage
        src="https://example.com/missing.png"
        alt="Produit casse"
        className="w-10 h-10"
        fallbackClassName="w-10 h-10"
      />
    );

    const brokenImg = screen.getByRole('img', { name: 'Produit casse' });
    fireEvent.error(brokenImg);

    expect(screen.getByTestId('product-image-fallback')).toBeInTheDocument();
    expect(screen.queryByRole('img')).not.toBeInTheDocument();

    rerender(
      <ProductImage
        src="https://example.com/fixed.png"
        alt="Produit casse"
        className="w-10 h-10"
        fallbackClassName="w-10 h-10"
      />
    );

    const fixedImg = screen.getByRole('img', { name: 'Produit casse' });
    expect(fixedImg).toHaveAttribute('src', 'https://example.com/fixed.png');
  });

  it('renders nothing when hideFallback is true and image fails', () => {
    render(
      <ProductImage
        src="https://example.com/missing.png"
        alt="Produit POS"
        className="w-10 h-10"
        hideFallback
      />
    );

    fireEvent.error(screen.getByRole('img', { name: 'Produit POS' }));

    expect(screen.queryByRole('img')).not.toBeInTheDocument();
    expect(screen.queryByTestId('product-image-fallback')).not.toBeInTheDocument();
  });
});
