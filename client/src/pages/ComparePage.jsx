import { useCompare } from '../hooks/useCompare';
import { Link } from 'react-router-dom';

export const ComparePage = () => {

  const { selectedProducts, removeFromCompare } = useCompare();

  const features = ['brand', 'category', 'rating', 'processor', 'ram', 'storage', 'weight', 'battery'];

  const getSpecValue = (product, feature) => {
    if (product[feature] !== undefined) return product[feature]; // returns the value of the spec if it is found in the main object
    if (product.specs[feature] !== undefined) return product.specs[feature]; // returns the value of the spec if it is not found in the main object but present in the specs object
    return '-';     // returns '-' if the spec is not found in the main object or the specs object
  };

  return (
    <div className="flex-1 min-h-screen py-16 px-6">
      <div className="max-w-5xl mx-auto">
        <h1 className="text-4xl font-serif font-extrabold text-ink tracking-tight mb-4">
          Product Comparison
        </h1>
        <p className="text-lg text-ink-light font-sans mb-10">
          Compare key features and technical specifications side-by-side.
        </p>

        {selectedProducts.length > 0 ? (
          <div className="bg-white/80 border border-black/5 rounded-3xl overflow-hidden shadow-sm backdrop-blur-md">
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-black/5 bg-black/[0.02]">
                    <th className="p-6 text-xs font-bold uppercase tracking-wider text-ink-light w-1/4">Specification</th>

                    {selectedProducts.map((product) => (
                      <th key={product.id} className="p-6 w-1/3 min-w-[200px] align-top relative group">
                        <button
                          onClick={() => removeFromCompare(product.id)}
                          className="absolute top-4 right-4 p-2 rounded-full bg-black/5 hover:bg-red-100 hover:text-red-600 text-ink-light opacity-0 group-hover:opacity-100 transition-all duration-200"
                          title="Remove from comparison" >

                          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M6 18L18 6M6 6l12 12"></path>
                          </svg>

                        </button>

                        <div className="text-xs font-semibold uppercase tracking-wider text-ink-light bg-black/5 px-2.5 py-1 rounded inline-block mb-3">
                          {product.brand}
                        </div>

                        <div className="text-xl font-serif font-bold text-ink mb-2 leading-snug">{product.name}</div>

                        <div className="text-2xl font-sans font-bold text-ink">
                          ₹{product.price.toLocaleString('en-IN')}
                        </div>

                      </th>
                    ))}
                  </tr>

                </thead>
                <tbody className="divide-y divide-black/5">

                  {features.map((feature) => (
                    <tr key={feature} className="hover:bg-black/[0.02] transition-colors duration-150">
                      <td className="p-6 text-sm font-semibold capitalize text-ink-light border-r border-black/5 bg-black/[0.01]">
                        {feature}
                      </td>
                      {selectedProducts.map((product) => (
                        <td key={product.id} className="p-6 text-sm font-medium text-ink">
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
          <div className="text-center py-16 border border-dashed border-black/10 rounded-3xl bg-white/50 backdrop-blur-sm shadow-sm">
            <p className="text-ink-light font-medium">Add products to compare.</p>
          </div>
        )}
      </div>
    </div>
  );
}
