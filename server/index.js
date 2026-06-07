import express from 'express';
import cors from 'cors';
import dotenv from 'dotenv';
import catalogRoutes from './routes/catalogRoutes.js';
import embedRoutes from './routes/embedRoutes.js';

dotenv.config();

const app = express();
const PORT = process.env.PORT || 5000;

// --- Global Middleware ---
app.use(cors());
app.use(express.json());

// --- Health Check ---
app.get('/health', (req, res) => {
  res.status(200).json({ status: 'ok' });
});

// --- API Routes ---
app.use('/api', catalogRoutes);
app.use('/api', embedRoutes);

// --- Start Server ---
app.listen(PORT, () => {
  console.log(`[Server] E-commerce Product Intelligence Engine running on port ${PORT}`);
});

// Port 5000 conflict resolved.

