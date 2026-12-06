// Svi zahtevi klijenta idu preko API Gateway-a (jedinstvena ulazna tačka u sistem).
const GATEWAY_URL = import.meta.env.VITE_API_URL

export const API_URL = `${GATEWAY_URL}/api/users`
export const FILES_API_URL = `${GATEWAY_URL}/api/files`
export const NOTIFICATIONS_API_URL = `${GATEWAY_URL}/api/notifications`