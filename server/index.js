import express from 'express';
import cors from 'cors';
import dotenv from 'dotenv';
import catalogRoutes from './routes/catalogRoutes.js';
import embedRoutes from './routes/embedRoutes.js';
import searchRoutes from './routes/searchRoutes.js';
import compareRoutes from './routes/compareRoutes.js';

dotenv.config();

const app = express();
const PORT = process.env.PORT || 5000;

app.use(cors());
app.use(express.json());


app.get('/health', (req, res) => {
  res.status(200).json({ status: 'ok' });
});


app.use('/api', catalogRoutes);
app.use('/api', embedRoutes);
app.use('/api', searchRoutes);
app.use('/api', compareRoutes); // Phase 9: Product Comparison

app.listen(PORT, () => {
  console.log(`[Server] E-commerce Product Intelligence Engine running on port ${PORT}`);
});


