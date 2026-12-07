// 基础查询 1：核对导入规模
MATCH (n:User)
RETURN count(n) AS user_count;

// 基础查询 2：查看指定用户的属性
MATCH (u:User {uid: 6})
RETURN u;

// 基础查询 3：按标签与属性过滤边（正向信任）
MATCH (a:User)-[r:Rated]->(b:User)
WHERE r.rating > 0 AND a.uid = 6
RETURN a.uid AS src, b.uid AS dst, r.rating AS rating, r.datetime AS datetime
ORDER BY r.rating DESC;
