import { useState } from 'react';

export default function ComparePage() {
  const [selectedProducts, setSelectedProducts] = useState([
    {
      id: '1',
      name: 'Dell Inspiron 14',
      brand: 'Dell',
      price: 48990,
      category: 'Laptop',
      rating: 4.2,
      specs: {
        weight: '1.4 kg',
        battery: '8 hrs',
        ram: '8GB',
        storage: '512GB SSD',
        processor: 'Intel Core i5'
      }
    },
    {
      id: '2',
      name: 'HP Pavilion 15',
      brand: 'HP',
      price: 52990,
      category: 'Laptop',
      rating: 4.4,
      specs: {
        weight: '1.75 kg',
        battery: '7 hrs',
        ram: '16GB',
        storage: '512GB SSD',
        processor: 'AMD Ryzen 5'
      }
    }
  ]);

  const features = ['brand', 'category', 'price', 'rating', 'processor', 'ram', 'storage', 'weight', 'battery'];

  const getSpecValue = (product, feature) => {
    if (feature === 'price') return `₹${product[feature].toLocaleString('en-IN')}`;
    if (product[feature] !== undefined) return product[feature];
    if (product.specs[feature] !== undefined) return product.specs[feature];
    return '-';
  };

  return (
    <div className="flex-1 min-h-screen py-12 px-6">
      <div className="max-w-5xl mx-auto">
        <h1 className="text-3xl font-extrabold text-white mb-2 bg-gradient-to-r from-white via-slate-100 to-slate-400 bg-clip-text text-transparent">
          Product Comparison
        </h1>
        <p className="text-slate-400 mb-8">
          Compare key features and technical specifications side-by-side.
        </p>

        {selectedProducts.length > 0 ? (
          <div className="bg-slate-900/40 border border-slate-800/80 rounded-2xl overflow-hidden shadow-2xl backdrop-blur-sm">
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-slate-800 bg-slate-900/80">
                    <th className="p-6 text-sm font-bold uppercase tracking-wider text-slate-400 w-1/4">Specification</th>
                    {selectedProducts.map((product) => (
                      <th key={product.id} className="p-6 w-1/3 min-w-[200px]">
                        <div className="text-xs font-semibold uppercase tracking-wider text-indigo-400 mb-1">
                          {product.brand}
                        </div>
                        <div className="text-lg font-bold text-white mb-2">{product.name}</div>
                        <div className="text-xl font-extrabold text-white">
                          ₹{product.price.toLocaleString('en-IN')}
                        </div>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {features.map((feature) => (
                    <tr key={feature} className="hover:bg-slate-900/20 transition-colors duration-150">
                      <td className="p-6 text-sm font-semibold capitalize text-slate-400 border-r border-slate-800/40">
                        {feature}
                      </td>
                      {selectedProducts.map((product) => (
                        <td key={product.id} className="p-6 text-sm text-slate-200">
                          {getSpecValue(product, feature)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ) : (
          <div className="text-center py-12 border border-dashed border-slate-800 rounded-2xl bg-slate-900/10">
            <p className="text-slate-500">Add products to compare.</p>
          </div>
        )}
      </div>
    </div>
  );
}
