const API_BASE = "/api";

export const api = {
    login: async (username, password) => {
        const formData = new FormData();
        formData.append("username", username);
        formData.append("password", password);
        const res = await fetch(`${API_BASE}/login`, {
            method: "POST",
            body: formData,
        });
        if (!res.ok) {
            const error = await res.json();
            throw new Error(error.detail || "Đăng nhập thất bại");
        }
        return res.json();
    },

    register: async (username, password) => {
        const res = await fetch(`${API_BASE}/register`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ username, password }),
        });
        if (!res.ok) {
            const error = await res.json();
            throw new Error(error.detail || "Đăng ký thất bại");
        }
        return res.json();
    },

    bookRoom: async (token, roomNumber, customerName) => {
        const res = await fetch(`${API_BASE}/book-room`, {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                Authorization: `Bearer ${token}`,
            },
            body: JSON.stringify({ room_number: roomNumber, customer_name: customerName }),
        });
        if (!res.ok) {
            const error = await res.json();
            throw new Error(error.detail || "Đặt phòng thất bại");
        }
        return res.json();
    },

    checkRoom: async (roomNumber) => {
        const res = await fetch(`${API_BASE}/check-room/${roomNumber}`);
        if (!res.ok) {
            const error = await res.json();
            throw new Error(error.detail || "Phòng không tồn tại");
        }
        return res.json();
    },

    logout: async (token) => {
        const res = await fetch(`${API_BASE}/logout`, {
            method: "POST",
            headers: { Authorization: `Bearer ${token}` },
        });
        if (!res.ok) {
            const error = await res.json();
            throw new Error(error.detail || "Đăng xuất thất bại");
        }
        return res.json();
    },
};

export const getWsUrl = (path) => {
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const host = window.location.host;
    return `${protocol}//${host}/ws${path}`;
};
