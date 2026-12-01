export type ConnectionState = "loading" | "connected" | "disconnected";

export interface HealthApiResponse {
  status: string;
  application: string;
}

export interface DatabaseHealthApiResponse {
  status: string;
  database: string;
}

export interface SystemStatus {
  backend: ConnectionState;
  database: ConnectionState;
  errorMessage: string | null;
}

