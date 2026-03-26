import NextAuth, { NextAuthOptions } from "next-auth";
import CredentialsProvider from "next-auth/providers/credentials";
import { sign } from "jsonwebtoken";

// Segredos vindos do ambiente - GARANTA QUE ESTÃO NO RAILWAY
const JWT_SECRET = process.env.JWT_SECRET || "sua_chave_secreta_padrao_local";
const NEXTAUTH_SECRET = process.env.NEXTAUTH_SECRET || "chave_aleatoria_para_cookies";

export const authOptions: NextAuthOptions = {
  // 1. Configuração da estratégia (Crucial para Credentials)
  session: {
    strategy: "jwt",
    maxAge: 24 * 60 * 60, 
  },

  providers: [
    CredentialsProvider({
      name: "Acesso Interno",
      credentials: {
        username: { label: "Usuário", type: "text" },
        password: { label: "Senha", type: "password" }
      },
      async authorize(credentials) {
        // Log para debug (aparecerá nos logs do Railway)
        console.log("Tentativa de login recebida para:", credentials?.username);

        const ADMIN_USER = process.env.ADMIN_USER || "auditor";
        const ADMIN_PASS = process.env.ADMIN_PASS || "senha123";

        if (
          credentials?.username === ADMIN_USER && 
          credentials?.password === ADMIN_PASS
        ) {
          return { 
            id: "1", 
            name: "Auditor Oficial", 
            email: "auditor@sistema.com" 
          };
        }
        
        console.error("Falha na autenticação: Credenciais não batem.");
        return null;
      }
    })
  ],

  callbacks: {
    async jwt({ token, user }) {
      if (user) {
        const payload = {
          sub: user.id,
          email: user.email,
          name: user.name,
          iat: Math.floor(Date.now() / 1000),
        };

        // Token para o FastAPI
        token.accessToken = sign(payload, JWT_SECRET, { 
          algorithm: "HS256", 
          expiresIn: "24h" 
        });
      }
      return token;
    },
    async session({ session, token }: any) {
      if (token) {
        session.accessToken = token.accessToken;
      }
      return session;
    }
  },

  secret: NEXTAUTH_SECRET,

  // 4. AJUSTE DE COOKIES PARA RAILWAY
  // Mudamos para uma configuração que aceita o redirecionamento em subdomínios .up.railway.app
  cookies: {
    sessionToken: {
      name: `next-auth.session-token`,
      options: {
        httpOnly: true,
        sameSite: 'lax', // Lax é mais permissivo que Strict para redirecionamentos
        path: '/',
        secure: true // Railway usa HTTPS obrigatoriamente
      }
    }
  },

  // 5. Tratamento de Erros
  pages: {
    signIn: "/", 
    error: "/api/auth/error", // Deixamos o padrão para você ver o erro se persistir
  },

  // Debug ativado para ver logs detalhados no painel do Railway
  debug: process.env.NODE_ENV === "development" || true, 
};

const handler = NextAuth(authOptions);
export { handler as GET, handler as POST };