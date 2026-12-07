// 复杂查询：识别高活跃、高信任的"意见领袖"用户
// 业务含义：在 Bitcoin OTC 场外交易网络中，正向评价数量多且平均评分高的用户，
// 通常拥有更强的声誉背书能力，是信任传播与异常评价检测的重点观察对象。
MATCH (a:User)-[r:Rated]->(b:User)
WHERE r.rating > 0
WITH a, count(DISTINCT b) AS trusted_users, avg(r.rating) AS avg_rating
WHERE trusted_users >= 20 AND avg_rating >= 5
RETURN a.uid AS uid, trusted_users, round(avg_rating, 2) AS avg_rating
ORDER BY trusted_users DESC, avg_rating DESC
LIMIT 10;

// 复杂查询（备选）：统计评分正负分布
MATCH ()-[r:Rated]->()
RETURN CASE WHEN r.rating > 0 THEN 'positive' ELSE 'negative' END AS sentiment,
       count(r) AS cnt
ORDER BY cnt DESC;
