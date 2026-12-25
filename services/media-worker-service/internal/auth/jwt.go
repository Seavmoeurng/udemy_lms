package auth

import (
	"errors"
	"strings"

	"github.com/golang-jwt/jwt/v5"
)

type Claims struct {
	UserID string
	Email  string
	Role   string
}

type jwtMapClaims struct {
	Email string `json:"email"`
	Role  string `json:"role"`
	Type  string `json:"type"`
	jwt.RegisteredClaims
}

// ParseBearerToken accepts user access tokens only.
func ParseBearerToken(authHeader, secret string) (Claims, error) {
	return parseToken(authHeader, secret, "access")
}

// IsServiceToken reports whether the header holds a valid token issued by another
// backend service, which has already done its own access check.
func IsServiceToken(authHeader, secret string) bool {
	_, err := parseToken(authHeader, secret, "service")
	return err == nil
}

func parseToken(authHeader, secret, tokenType string) (Claims, error) {
	if authHeader == "" {
		return Claims{}, errors.New("missing Authorization header")
	}
	parts := strings.SplitN(authHeader, " ", 2)
	if len(parts) != 2 || !strings.EqualFold(parts[0], "Bearer") || strings.TrimSpace(parts[1]) == "" {
		return Claims{}, errors.New("invalid Authorization Bearer token")
	}

	tokenStr := strings.TrimSpace(parts[1])
	parsed, err := jwt.ParseWithClaims(tokenStr, &jwtMapClaims{}, func(t *jwt.Token) (any, error) {
		if _, ok := t.Method.(*jwt.SigningMethodHMAC); !ok {
			return nil, errors.New("unexpected JWT signing algorithm")
		}
		return []byte(secret), nil
	})
	if err != nil || !parsed.Valid {
		return Claims{}, errors.New("invalid or expired access token")
	}

	claims, ok := parsed.Claims.(*jwtMapClaims)
	if !ok || claims.Type != tokenType || claims.Subject == "" {
		return Claims{}, errors.New("invalid access token claims")
	}

	return Claims{
		UserID: claims.Subject,
		Email:  claims.Email,
		Role:   claims.Role,
	}, nil
}

