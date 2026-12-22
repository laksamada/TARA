export const PRODUCTS = [
  { id: "gelas", name: "Gelas keramik", price: 45000 },
  { id: "teh", name: "Teh melati 50 g", price: 32000 },
  { id: "nampan", name: "Nampan rotan", price: 88000 },
];

export const VOUCHERS = { HEMAT10: 10 };

export function product(id) {
  return PRODUCTS.find(item => item.id === id);
}
